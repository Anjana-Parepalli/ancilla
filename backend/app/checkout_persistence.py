"""Atomic persistence for server-issued checkout manifests."""

import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path

from backend.app.domain.checkout import (
    PurchaseManifest,
    issue_purchase_manifest,
    require_checkout_candidate,
)
from backend.app.domain.controlled_offers import ControlledOffer
from backend.app.services.shopping import ShoppingResult


class CheckoutRepository:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self) -> None:
        with closing(sqlite3.connect(self.path)) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS checkout_manifests (
                    id TEXT PRIMARY KEY,
                    snapshot_id TEXT NOT NULL,
                    snapshot_version INTEGER NOT NULL,
                    owner_hash TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'issued',
                    paypal_order_id TEXT UNIQUE
                )
                """
            )

    def issue(
        self,
        snapshot_id: str,
        owner_hash: str,
        offer_id: str,
        offers: Mapping[str, ControlledOffer],
    ) -> PurchaseManifest:
        """Validate and persist a manifest against one snapshot version."""

        with closing(
            sqlite3.connect(self.path, timeout=10)
        ) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT payload, status, version
                FROM live_shopping
                WHERE id = ? AND owner_hash = ?
                """,
                (snapshot_id, owner_hash),
            ).fetchone()

            if row is None:
                raise KeyError(snapshot_id)

            payload, status, version = row

            if status != "assessed":
                raise ValueError(
                    "Checkout requires an assessed shopping snapshot"
                )

            result = ShoppingResult.model_validate_json(payload)

            offer = offers.get(offer_id)
            if offer is None:
                raise ValueError(
                    "Offer is not authorized for checkout"
                )

            manifest = issue_purchase_manifest(
                result=result,
                snapshot_id=snapshot_id,
                offer=offer,
            )

            connection.execute(
                """
                INSERT INTO checkout_manifests (
                    id,
                    snapshot_id,
                    snapshot_version,
                    owner_hash,
                    payload,
                    status
                )
                VALUES (?, ?, ?, ?, ?, 'issued')
                """,
                (
                    str(manifest.manifest_id),
                    snapshot_id,
                    version,
                    owner_hash,
                    manifest.model_dump_json(),
                ),
            )

            return manifest

    def get_valid_manifest(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> PurchaseManifest:
        """Retrieve a currently eligible, browser-owned manifest."""

        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                """
                SELECT
                    m.payload,
                    m.status,
                    m.snapshot_version,
                    s.payload,
                    s.status,
                    s.version
                FROM checkout_manifests AS m
                JOIN live_shopping AS s
                  ON s.id = m.snapshot_id
                 AND s.owner_hash = m.owner_hash
                WHERE m.id = ?
                  AND m.owner_hash = ?
                """,
                (manifest_id, owner_hash),
            ).fetchone()

        if row is None:
            raise KeyError(manifest_id)

        (
            manifest_payload,
            manifest_status,
            manifest_version,
            shopping_payload,
            shopping_status,
            shopping_version,
        ) = row

        if manifest_status != "issued":
            raise ValueError("Manifest is not available for order creation")

        manifest = PurchaseManifest.model_validate_json(
            manifest_payload
        )

        if manifest.is_expired():
            raise ValueError("Purchase manifest has expired")

        if shopping_status != "assessed":
            raise ValueError("Shopping snapshot is not assessed")

        if shopping_version != manifest_version:
            raise ValueError("Shopping snapshot changed after manifest issuance")

        shopping = ShoppingResult.model_validate_json(
            shopping_payload
        )

        require_checkout_candidate(
            shopping,
            manifest.product_id,
        )

        return manifest

    def reserve_order_creation(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> PurchaseManifest:
        """Atomically reserve an eligible manifest for PayPal order creation."""

        with closing(
            sqlite3.connect(self.path, timeout=10)
        ) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute(
                """
                SELECT
                    m.payload,
                    m.status,
                    m.snapshot_version,
                    s.payload,
                    s.status,
                    s.version
                FROM checkout_manifests AS m
                JOIN live_shopping AS s
                  ON s.id = m.snapshot_id
                 AND s.owner_hash = m.owner_hash
                WHERE m.id = ?
                  AND m.owner_hash = ?
                """,
                (manifest_id, owner_hash),
            ).fetchone()

            if row is None:
                raise KeyError(manifest_id)

            (
                manifest_payload,
                manifest_status,
                manifest_version,
                shopping_payload,
                shopping_status,
                shopping_version,
            ) = row

            if manifest_status != "issued":
                raise ValueError(
                    "Manifest is not available for order creation"
                )

            manifest = PurchaseManifest.model_validate_json(
                manifest_payload
            )

            if manifest.is_expired():
                raise ValueError("Purchase manifest has expired")

            if shopping_status != "assessed":
                raise ValueError("Shopping snapshot is not assessed")

            if shopping_version != manifest_version:
                raise ValueError(
                    "Shopping snapshot changed after manifest issuance"
                )

            shopping = ShoppingResult.model_validate_json(
                shopping_payload
            )

            require_checkout_candidate(
                shopping,
                manifest.product_id,
            )

            cursor = connection.execute(
                """
                UPDATE checkout_manifests
                SET status = 'creating_order'
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'issued'
                """,
                (manifest_id, owner_hash),
            )

            if cursor.rowcount != 1:
                raise ValueError(
                    "Manifest reservation failed"
                )

            return manifest

    def record_paypal_order(
        self,
        manifest_id: str,
        owner_hash: str,
        paypal_order_id: str,
    ) -> None:
        """Record the PayPal order after successful Sandbox creation."""

        if not paypal_order_id:
            raise ValueError("PayPal order ID is required")

        with closing(
            sqlite3.connect(self.path, timeout=10)
        ) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE checkout_manifests
                SET status = 'awaiting_approval',
                    paypal_order_id = ?
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'creating_order'
                  AND paypal_order_id IS NULL
                """,
                (
                    paypal_order_id,
                    manifest_id,
                    owner_hash,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError(
                    "PayPal order could not be recorded"
                )