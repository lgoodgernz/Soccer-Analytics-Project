import pandas as pd

from db import get_connection


def main():
    conn = get_connection()
    try:
        df = pd.read_sql_query("SELECT version() AS postgres_version;", conn)
        print("Connected successfully!")
        print(df.to_string(index=False))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
