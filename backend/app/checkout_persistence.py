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
                    paypal_order_id TEXT UNIQUE,
                    paypal_capture_id TEXT UNIQUE,
                    authorized_at TEXT
                )
                """
            )

            columns = {
                row[1]
                for row in connection.execute(
                    "PRAGMA table_info(checkout_manifests)"
                )
            }

            if "paypal_capture_id" not in columns:
                connection.execute(
                    "ALTER TABLE checkout_manifests "
                    "ADD COLUMN paypal_capture_id TEXT"
                )

            if "authorized_at" not in columns:
                connection.execute(
                    "ALTER TABLE checkout_manifests "
                    "ADD COLUMN authorized_at TEXT"
                )

            connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS
                    idx_checkout_paypal_capture_id
                ON checkout_manifests(paypal_capture_id)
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
    
    def reserve_capture(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> tuple[PurchaseManifest, str]:
        """Atomically reserve one PayPal capture attempt."""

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
                    m.paypal_order_id,
                    m.authorized_at,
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
                paypal_order_id,
                authorized_at,
                shopping_payload,
                shopping_status,
                shopping_version,
            ) = row

            if manifest_status != "awaiting_approval":
                raise ValueError("Manifest is not awaiting approval")

            if authorized_at is None:
                raise ValueError(
                    "Explicit purchase authorization is required"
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

            if not paypal_order_id:
                raise ValueError("Manifest has no PayPal order")

            cursor = connection.execute(
                """
                UPDATE checkout_manifests
                SET status = 'capturing'
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'awaiting_approval'
                """,
                (manifest_id, owner_hash),
            )

            if cursor.rowcount != 1:
                raise ValueError("Capture reservation failed")

            return manifest, paypal_order_id

    def get_captured_receipt(
        self,
        snapshot_id: str,
        owner_hash: str,
    ) -> tuple[PurchaseManifest, str] | None:
        """Read the latest verified capture for an owned shopping session."""

        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                """
                SELECT payload, paypal_capture_id
                FROM checkout_manifests
                WHERE snapshot_id = ?
                AND owner_hash = ?
                AND status = 'captured'
                AND paypal_capture_id IS NOT NULL
                ORDER BY rowid DESC
                LIMIT 1
                """,
                (snapshot_id, owner_hash),
            ).fetchone()

        if row is None:
            return None

        manifest = PurchaseManifest.model_validate_json(row[0])
        return manifest, row[1]
    
    def record_capture(
        self,
        manifest_id: str,
        owner_hash: str,
        capture_id: str,
    ) -> None:
        """Persist a verified completed PayPal capture."""

        if not capture_id:
            raise ValueError("PayPal capture ID is required")

        with closing(
            sqlite3.connect(self.path, timeout=10)
        ) as connection, connection:
            cursor = connection.execute(
                """
                UPDATE checkout_manifests
                SET status = 'captured',
                    paypal_capture_id = ?
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'capturing'
                  AND paypal_capture_id IS NULL
                """,
                (
                    capture_id,
                    manifest_id,
                    owner_hash,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError(
                    "PayPal capture could not be recorded"
                )


    def authorize_capture(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> PurchaseManifest:
        """Record explicit authorization for current purchase terms."""

        from datetime import UTC, datetime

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
                    m.authorized_at,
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
                payload,
                status,
                manifest_version,
                authorized_at,
                shopping_payload,
                shopping_status,
                shopping_version,
            ) = row

            if status != "awaiting_approval":
                raise ValueError(
                    "Manifest is not awaiting purchase authorization"
                )

            if authorized_at is not None:
                raise ValueError("Purchase already authorized")

            manifest = PurchaseManifest.model_validate_json(payload)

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
                SET authorized_at = ?
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'awaiting_approval'
                  AND authorized_at IS NULL
                """,
                (
                    datetime.now(UTC).isoformat(),
                    manifest_id,
                    owner_hash,
                ),
            )

            if cursor.rowcount != 1:
                raise ValueError("Purchase authorization failed")

            return manifest


    def get_order_for_verification(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> tuple[PurchaseManifest, str]:
        """Read an existing PayPal order without changing checkout state."""

        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                """
                SELECT payload, paypal_order_id
                FROM checkout_manifests
                WHERE id = ?
                AND owner_hash = ?
                """,
                (manifest_id, owner_hash),
            ).fetchone()

        if row is None:
            raise ValueError("Checkout manifest not found")

        payload, order_id = row

        if not order_id:
            raise ValueError(
                "No PayPal order exists for this manifest"
            )

        manifest = PurchaseManifest.model_validate_json(payload)

        return manifest, order_id


    def get_manifest_for_authorization(
        self,
        manifest_id: str,
        owner_hash: str,
    ) -> PurchaseManifest:
        """Read the terms awaiting explicit authorization."""

        with closing(sqlite3.connect(self.path)) as connection:
            row = connection.execute(
                """
                SELECT payload
                FROM checkout_manifests
                WHERE id = ?
                  AND owner_hash = ?
                  AND status = 'awaiting_approval'
                  AND authorized_at IS NULL
                """,
                (manifest_id, owner_hash),
            ).fetchone()

        if row is None:
            raise KeyError(manifest_id)

        manifest = PurchaseManifest.model_validate_json(row[0])

        if manifest.is_expired():
            raise ValueError("Purchase manifest has expired")

        return manifest