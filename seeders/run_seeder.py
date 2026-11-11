from seeders.branch_seeder import seed_branches
from seeders.user_seeder import seed_users


def run_seeders():

    seed_branches()
    seed_users()

    print("Semua seeder berhasil dijalankan.")


if __name__ == "__main__":
    run_seeders()
