import pytest
from copy import deepcopy
from flask_jwt_extended import create_access_token
from werkzeug.security import generate_password_hash

from app import create_app
from services import (
    store_service,
    user_service,
    auth_service,
    category_service,
    product_service,
    inventory_service,
    promotion_service,
    voucher_service,
    cart_service,
    pos_transaction_service,
    manager_service,
    admin_report_service,
    audit_service
)
from resources import pos_transaction_resource


class MockUpdateResult:
    """
    Meniru objek hasil update PyMongo (UpdateResult).
    Mendukung pengecekan boolean (if res:) dan atribut modified_count.
    """
    def __init__(self, modified_count=0):
        self.modified_count = modified_count
        self.matched_count = modified_count

    def __bool__(self):
        return self.modified_count > 0


class MockMongoCollection:
    """
    Simulasi in-memory PyMongo Collection untuk pengujian otomatis (Unit Testing)
    tanpa memerlukan koneksi internet/MongoDB Atlas asli.
    Dibuat dengan if-else sederhana dan tanpa *args / **kwargs.
    """
    def __init__(self, initial_data=None):
        if initial_data is None:
            self.docs = []
        else:
            self.docs = deepcopy(initial_data)

    def _matches(self, doc, query):
        """Mengecek apakah dokumen cocok dengan kriteria query"""
        for key, value in query.items():
            if isinstance(value, dict):
                # Dukungan operator $ne
                if "$ne" in value:
                    if doc.get(key) == value["$ne"]:
                        return False
                # Dukungan operator $in
                if "$in" in value:
                    doc_val = doc.get(key)
                    in_list = value["$in"]
                    if isinstance(doc_val, list):
                        has_overlap = False
                        for item in doc_val:
                            if item in in_list:
                                has_overlap = True
                                break
                        if not has_overlap:
                            return False
                    else:
                        if doc_val not in in_list:
                            return False
                # Dukungan operator $gte
                if "$gte" in value:
                    doc_val = doc.get(key)
                    if doc_val is None or doc_val < value["$gte"]:
                        return False
                # Dukungan operator $lte
                if "$lte" in value:
                    doc_val = doc.get(key)
                    if doc_val is None or doc_val > value["$lte"]:
                        return False
            else:
                if doc.get(key) != value:
                    return False
        return True

    def find_one(self, query=None):
        if query is None:
            query = {}
        for doc in self.docs:
            if self._matches(doc, query):
                return deepcopy(doc)
        return None

    def find(self, query=None):
        if query is None:
            query = {}
        results = []
        for doc in self.docs:
            if self._matches(doc, query):
                results.append(deepcopy(doc))
        return results

    def insert_one(self, doc):
        self.docs.append(deepcopy(doc))
        return True

    def insert_many(self, docs):
        for doc in docs:
            self.docs.append(deepcopy(doc))
        return True

    def update_one(self, filter_query, update_data, upsert=False):
        set_fields = update_data.get("$set", {})
        inc_fields = update_data.get("$inc", {})

        for doc in self.docs:
            if self._matches(doc, filter_query):
                for k, v in set_fields.items():
                    doc[k] = deepcopy(v)
                for k, v in inc_fields.items():
                    doc[k] = doc.get(k, 0) + v
                return MockUpdateResult(modified_count=1)

        if upsert:
            new_doc = deepcopy(filter_query)
            for k, v in set_fields.items():
                new_doc[k] = deepcopy(v)
            for k, v in inc_fields.items():
                new_doc[k] = v
            self.docs.append(new_doc)
            return MockUpdateResult(modified_count=1)

        return MockUpdateResult(modified_count=0)

    def update_many(self, filter_query, update_data):
        set_fields = update_data.get("$set", {})
        inc_fields = update_data.get("$inc", {})
        count = 0
        for doc in self.docs:
            if self._matches(doc, filter_query):
                for k, v in set_fields.items():
                    doc[k] = deepcopy(v)
                for k, v in inc_fields.items():
                    doc[k] = doc.get(k, 0) + v
                count += 1
        return MockUpdateResult(modified_count=count)

    def find_one_and_update(self, filter_query, update_data):
        set_fields = update_data.get("$set", {})
        inc_fields = update_data.get("$inc", {})

        for doc in self.docs:
            if self._matches(doc, filter_query):
                for k, v in set_fields.items():
                    doc[k] = deepcopy(v)
                for k, v in inc_fields.items():
                    doc[k] = doc.get(k, 0) + v
                return deepcopy(doc)
        return None

    def count_documents(self, query=None):
        if query is None:
            query = {}
        count = 0
        for doc in self.docs:
            if self._matches(doc, query):
                count = count + 1
        return count


@pytest.fixture
def mock_stores_data():
    return [
        {
            "_id": "STR-JKT-001",
            "store_name": "Cabang Sudirman",
            "address": "Jl. Jend. Sudirman No. 1, Jakarta",
            "city": "Jakarta",
            "phone_number": "021-5551234",
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG SUDIRMAN",
                "footer": "Barang promo tidak dapat ditukar."
            },
            "is_active": True
        },
        {
            "_id": "STR-BYL-001",
            "store_name": "Cabang Boyolali",
            "address": "Jl. Pandanaran No. 45, Boyolali",
            "city": "Boyolali",
            "phone_number": "0276-321456",
            "receipt_config": {
                "header": "TOKO RITEL KITA - CABANG BOYOLALI",
                "footer": "Terima kasih atas kunjungan Anda."
            },
            "is_active": True
        }
    ]


@pytest.fixture
def mock_users_data():
    return [
        {
            "_id": "USR-9001",
            "username": "sysadmin",
            "password_hash": generate_password_hash("admin123"),
            "full_name": "System Administrator",
            "role": "SYS_ADMIN",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-8000",
            "username": "adminproduk",
            "password_hash": generate_password_hash("adminproduk123"),
            "full_name": "Admin Produk",
            "role": "ADMIN_PRODUK",
            "store_id": None,
            "is_active": True
        },
        {
            "_id": "USR-8001",
            "username": "manager",
            "password_hash": generate_password_hash("manager123"),
            "full_name": "Andi Manager",
            "role": "MANAGER",
            "store_id": "STR-JKT-001",
            "is_active": True
        },
        {
            "_id": "USR-1002",
            "username": "kasir",
            "password_hash": generate_password_hash("kasir123"),
            "full_name": "Budi Santoso",
            "role": "KASIR",
            "store_id": "STR-JKT-001",
            "is_active": True
        }
    ]


@pytest.fixture
def mock_categories_data():
    return [
        {
            "_id": "CAT-MNM",
            "category_name": "Minuman",
            "is_active": True
        },
        {
            "_id": "CAT-MKN",
            "category_name": "Makanan",
            "is_active": True
        }
    ]


@pytest.fixture
def mock_products_data():
    return [
        {
            "_id": "PROD-KOP-001",
            "category_id": "CAT-MNM",
            "product_name": "Kopi Susu Gula Aren",
            "barcode": "8991234567890",
            "base_price": 18000.0,
            "average_cost": 8000.0,
            "is_active": True
        },
        {
            "_id": "PROD-ROT-001",
            "category_id": "CAT-MKN",
            "product_name": "Roti Coklat Keju",
            "barcode": "8991234567892",
            "base_price": 15000.0,
            "average_cost": 7000.0,
            "is_active": True
        },
        {
            "_id": "PROD-MAHAL-001",
            "category_id": "CAT-MNM",
            "product_name": "Matcha Premium Import",
            "barcode": "8991234567899",
            "base_price": 35000.0,
            "average_cost": 30000.0,
            "is_active": True
        }
    ]


@pytest.fixture
def mock_inventory_data():
    return [
        {
            "_id": "INV-STR-JKT-001-PROD-KOP-001",
            "store_id": "STR-JKT-001",
            "product_id": "PROD-KOP-001",
            "stock_qty": 50,
            "quarantined_qty": 0,
            "is_quarantined": False
        },
        {
            "_id": "INV-STR-JKT-001-PROD-ROT-001",
            "store_id": "STR-JKT-001",
            "product_id": "PROD-ROT-001",
            "stock_qty": 40,
            "quarantined_qty": 0,
            "is_quarantined": False
        },
        {
            "_id": "INV-STR-BYL-001-PROD-KOP-001",
            "store_id": "STR-BYL-001",
            "product_id": "PROD-KOP-001",
            "stock_qty": 30,
            "quarantined_qty": 0,
            "is_quarantined": False
        }
    ]


@pytest.fixture
def fake_stores(mock_stores_data):
    return MockMongoCollection(mock_stores_data)


@pytest.fixture
def fake_users(mock_users_data):
    return MockMongoCollection(mock_users_data)


@pytest.fixture
def fake_categories(mock_categories_data):
    return MockMongoCollection(mock_categories_data)


@pytest.fixture
def fake_products(mock_products_data):
    return MockMongoCollection(mock_products_data)


@pytest.fixture
def fake_inventory(mock_inventory_data):
    return MockMongoCollection(mock_inventory_data)


@pytest.fixture
def fake_promotions():
    return MockMongoCollection([])


@pytest.fixture
def fake_vouchers():
    return MockMongoCollection([])


@pytest.fixture
def fake_transactions():
    return MockMongoCollection([])


@pytest.fixture
def fake_register_sessions():
    return MockMongoCollection([])


@pytest.fixture
def client(monkeypatch, fake_stores, fake_users, fake_categories, fake_products, fake_inventory, fake_promotions, fake_vouchers, fake_transactions, fake_register_sessions):
    # Patch database di seluruh service terpusat
    monkeypatch.setattr(store_service, "master_stores", fake_stores)
    monkeypatch.setattr(user_service, "master_stores", fake_stores)
    monkeypatch.setattr(user_service, "master_users", fake_users)
    monkeypatch.setattr(auth_service, "master_users", fake_users)

    # Patch modul kategori, produk, dan inventaris
    monkeypatch.setattr(category_service, "master_categories", fake_categories)
    monkeypatch.setattr(category_service, "master_products", fake_products)
    monkeypatch.setattr(product_service, "master_categories", fake_categories)
    monkeypatch.setattr(product_service, "master_products", fake_products)
    monkeypatch.setattr(inventory_service, "store_inventory", fake_inventory)

    # Patch modul promosi dan voucher
    monkeypatch.setattr(promotion_service, "master_promo", fake_promotions)
    monkeypatch.setattr(promotion_service, "promotions", fake_promotions)
    monkeypatch.setattr(promotion_service, "master_products", fake_products)
    monkeypatch.setattr(voucher_service, "master_voucher", fake_vouchers)
    monkeypatch.setattr(voucher_service, "vouchers", fake_vouchers)

    # Patch modul cart service (kalkulator keranjang)
    monkeypatch.setattr(cart_service, "master_products", fake_products)
    monkeypatch.setattr(cart_service, "store_inventory", fake_inventory)
    monkeypatch.setattr(cart_service, "master_promo", fake_promotions)
    monkeypatch.setattr(cart_service, "promotions", fake_promotions)
    monkeypatch.setattr(cart_service, "master_voucher", fake_vouchers)
    monkeypatch.setattr(cart_service, "vouchers", fake_vouchers)

    # Patch modul transaksi POS & Register Sessions
    monkeypatch.setattr(pos_transaction_service, "master_stores", fake_stores)
    monkeypatch.setattr(pos_transaction_resource, "master_stores", fake_stores)
    monkeypatch.setattr(pos_transaction_service, "master_products", fake_products)
    monkeypatch.setattr(pos_transaction_service, "master_categories", fake_categories)
    monkeypatch.setattr(pos_transaction_service, "store_inventory", fake_inventory)
    monkeypatch.setattr(pos_transaction_service, "master_voucher", fake_vouchers)
    monkeypatch.setattr(pos_transaction_service, "vouchers", fake_vouchers)
    monkeypatch.setattr(pos_transaction_service, "transactions", fake_transactions)
    monkeypatch.setattr(pos_transaction_service, "register_sessions", fake_register_sessions)

    # Patch modul Manager Service
    monkeypatch.setattr(manager_service, "master_stores", fake_stores)
    monkeypatch.setattr(manager_service, "master_products", fake_products)
    monkeypatch.setattr(manager_service, "store_inventory", fake_inventory)
    monkeypatch.setattr(manager_service, "transactions", fake_transactions)
    monkeypatch.setattr(manager_service, "register_sessions", fake_register_sessions)

    # Patch modul Admin Report Service
    monkeypatch.setattr(admin_report_service, "transactions", fake_transactions)
    monkeypatch.setattr(admin_report_service, "master_stores", fake_stores)
    monkeypatch.setattr(admin_report_service, "master_products", fake_products)
    monkeypatch.setattr(admin_report_service, "master_categories", fake_categories)
    monkeypatch.setattr(admin_report_service, "master_promo", fake_promotions)
    monkeypatch.setattr(admin_report_service, "promotions", fake_promotions)
    monkeypatch.setattr(admin_report_service, "master_voucher", fake_vouchers)
    monkeypatch.setattr(admin_report_service, "vouchers", fake_vouchers)

    # Patch modul Audit Log Service
    fake_audit_logs = MockMongoCollection([])
    monkeypatch.setattr(audit_service, "audit_logs", fake_audit_logs)

    flask_app = create_app()
    flask_app.config["TESTING"] = True

    with flask_app.test_client() as test_client:
        yield test_client


def generate_test_header(app_instance, user_id, role, store_id=None):
    """Membuat Authorization Header Bearer token untuk pengujian"""
    with app_instance.application.app_context():
        token = create_access_token(
            identity=user_id,
            additional_claims={
                "username": f"user_{role.lower()}",
                "role": role,
                "store_id": store_id
            }
        )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sysadmin_headers(client):
    return generate_test_header(client, "USR-9001", "SYS_ADMIN", None)


@pytest.fixture
def admin_hq_headers(client):
    return generate_test_header(client, "USR-8000", "ADMIN_PRODUK", None)


@pytest.fixture
def manager_headers(client):
    return generate_test_header(client, "USR-8001", "MANAGER", "STR-JKT-001")


@pytest.fixture
def manager_sby_headers(client):
    return generate_test_header(client, "USR-8003", "MANAGER", "STR-SBY-001")


@pytest.fixture
def cashier_headers(client):
    return generate_test_header(client, "USR-1002", "KASIR", "STR-JKT-001")
