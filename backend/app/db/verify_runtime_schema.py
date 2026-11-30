from app.db.runtime_store import RuntimeStore


def main() -> None:
    missing_tables = RuntimeStore().verify_schema()
    if missing_tables:
        raise SystemExit(f"Missing runtime tables: {', '.join(missing_tables)}")
    print("Runtime schema verified.")


if __name__ == "__main__":
    main()
