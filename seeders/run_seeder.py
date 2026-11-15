from seeders.store_seeder import seed_stores
from seeders.user_seeder import seed_users

def run_seeders():
    print("Memulai proses seeding database POS v3.0...")
    
    seed_stores()
    seed_users()

    print("Semua seeder berhasil dijalankan dengan sukses.")

if __name__ == "__main__":
    run_seeders()