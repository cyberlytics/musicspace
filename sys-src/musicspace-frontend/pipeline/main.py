import argparse
import os
import psycopg2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
COVER_CACHE_DIR = os.path.join(BASE_DIR, "data", "cached_covers")


def main(out_dir: str) -> None:
    os.makedirs(COVER_CACHE_DIR, exist_ok=True)
    conn = psycopg2.connect(
        host="db",
        port="5432",
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
    )

    # check COVER_CACHE_DIR for already-fetched data before hitting any external source
    # query db + calculate tiles + write tile depth to db + render atlases + write files into out_dir

    with open(os.path.join(out_dir, "demo.txt"), "w") as f:
        f.write("musicspace frontend-pipeline demo file\n")

    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    main(args.out)
