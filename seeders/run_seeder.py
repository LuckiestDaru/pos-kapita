import sys
import os

# Menambahkan root project ke sys.path agar modul root & seeders terbaca
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from seeders.store_seeder import seed_stores
from seeders.user_seeder import seed_users
from seeders.product_seeder import seed_products
from seeders.inventory_seeder import seed_inventory


def run_seeders():
    print("Memulai proses seeding database POS Enterprise...")
    seed_stores()
    seed_users()
    seed_products()
    seed_inventory()
    print("Semua seeder database berhasil dijalankan dengan sukses.")


if __name__ == "__main__":
    run_seeders()
