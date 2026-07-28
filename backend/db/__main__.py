"""Allow `python -m db.seed` as an alternative to scripts/seed_admin.py."""

from db.seed import seed_admin_user


def main() -> None:
    result = seed_admin_user()
    print(result.message)


if __name__ == "__main__":
    main()
