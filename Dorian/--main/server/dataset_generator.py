from __future__ import annotations

import argparse
import csv
import json
import math
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Iterable


STORAGE_DIR = Path(__file__).resolve().parent / "storage"


@dataclass(frozen=True)
class DatasetConfig:
    cars: int = 260
    clients: int = 180
    deals: int = 240
    seed: int = 42
    date_from: str = "2025-01-01"
    date_to: str | None = None


CAR_CATALOG: list[tuple[str, str, int]] = [
    ("Toyota", "Camry", 2850000),
    ("Toyota", "Corolla", 1850000),
    ("Toyota", "RAV4", 3250000),
    ("Kia", "Rio", 1300000),
    ("Kia", "Sportage", 2850000),
    ("Kia", "K5", 2650000),
    ("Hyundai", "Solaris", 1250000),
    ("Hyundai", "Creta", 2050000),
    ("Hyundai", "Tucson", 2950000),
    ("Lada", "Vesta", 1150000),
    ("Lada", "Granta", 780000),
    ("Volkswagen", "Polo", 1350000),
    ("Volkswagen", "Tiguan", 2900000),
    ("Skoda", "Octavia", 2100000),
    ("Skoda", "Rapid", 1300000),
    ("Renault", "Duster", 1550000),
    ("Renault", "Logan", 850000),
    ("Nissan", "Qashqai", 2250000),
    ("Nissan", "X-Trail", 2750000),
    ("Mazda", "CX-5", 2950000),
    ("Ford", "Focus", 1050000),
    ("BMW", "X5", 6200000),
    ("BMW", "3 Series", 3400000),
    ("Audi", "A4", 3300000),
    ("Audi", "Q5", 4700000),
    ("Mercedes-Benz", "E-Class", 5200000),
    ("Chery", "Tiggo 7 Pro", 2850000),
    ("Haval", "Jolion", 2450000),
    ("Geely", "Coolray", 2250000),
]

SOURCES: list[tuple[str, float]] = [
    ("site", 0.26),
    ("call", 0.21),
    ("ads", 0.25),
    ("walkin", 0.14),
    ("partners", 0.14),
]

SOURCE_EFFECT = {
    "site": 0.04,
    "call": 0.01,
    "ads": -0.06,
    "walkin": 0.16,
    "partners": 0.12,
}

MANAGER_EFFECT = {
    "manager": 0.04,
    "lead": 0.08,
    "admin": -0.02,
}

FIRST_NAMES = [
    "Алексей",
    "Дмитрий",
    "Иван",
    "Максим",
    "Сергей",
    "Андрей",
    "Никита",
    "Ольга",
    "Анна",
    "Мария",
    "Елена",
    "Ирина",
    "Татьяна",
    "Виктория",
]

PATRONYMICS = [
    "Александрович",
    "Сергеевич",
    "Дмитриевич",
    "Иванович",
    "Андреевич",
    "Алексеевич",
    "Александровна",
    "Сергеевна",
    "Дмитриевна",
    "Ивановна",
    "Андреевна",
    "Алексеевна",
]

LAST_NAMES = [
    "Иванов",
    "Петров",
    "Смирнов",
    "Кузнецов",
    "Соколов",
    "Попов",
    "Морозов",
    "Волков",
    "Новиков",
    "Федоров",
    "Михайлов",
    "Козлов",
    "Семенов",
    "Егоров",
    "Павлов",
]

CLIENT_NOTES = [
    "первичный клиент",
    "интересовался трейд-ин",
    "просил расчет кредита",
    "сравнивает несколько моделей",
    "готов к повторному контакту",
    "нужен семейный автомобиль",
    "ищет автомобиль для работы",
]


def _parse_date(value: str | None, fallback: date) -> date:
    if not value:
        return fallback
    return date.fromisoformat(value)


def _dt(value: date, rng: random.Random) -> datetime:
    return datetime.combine(value, time(hour=rng.randint(9, 19), minute=rng.choice([0, 10, 20, 30, 40, 50])))


def _weighted_choice(rng: random.Random, items: Iterable[tuple[str, float]]) -> str:
    names = []
    weights = []
    for name, weight in items:
        names.append(name)
        weights.append(weight)
    return rng.choices(names, weights=weights, k=1)[0]


def _round_to(value: float, step: int) -> int:
    return int(round(value / step) * step)


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _split_car_name(name: str) -> tuple[str, str]:
    parts = " ".join(name.replace(",", " ").split()).split(" ")
    if not parts:
        return "Unknown", "Model"
    brand = parts[0][:100]
    model = " ".join(parts[1:])[:100] or "Model"
    return brand, model


def _to_int(raw: Any, default: int = 0) -> int:
    if raw is None:
        return default
    text = str(raw).replace(",", "").replace(" ", "").strip()
    if not text:
        return default
    try:
        return int(float(text))
    except ValueError:
        return default


def load_cardekho_cars(path: Path, *, limit: int, price_factor: float = 1.0) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            name = row.get("name") or row.get("Name") or row.get("Car_Name") or row.get("car_name")
            year = _to_int(row.get("year") or row.get("Year"))
            price = _to_int(row.get("selling_price") or row.get("Selling_Price") or row.get("selling price"))
            mileage = _to_int(row.get("km_driven") or row.get("Kms_Driven") or row.get("km driven"))
            if not name or year < 1950 or price <= 0:
                continue
            brand, model = _split_car_name(name)
            rows.append(
                {
                    "brand": brand,
                    "model": model,
                    "year": year,
                    "mileage": max(0, mileage),
                    "price": max(150000, _round_to(price * price_factor, 10000)),
                }
            )
            if len(rows) >= limit:
                break
    return rows


def _generate_cars(rng: random.Random, count: int, *, seed: int, date_to: date, base_rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    cars: list[dict[str, Any]] = []
    current_year = date_to.year
    base_rows = list(base_rows or [])

    for i in range(count):
        if i < len(base_rows):
            base = dict(base_rows[i])
            brand = str(base["brand"])
            model = str(base["model"])
            year = int(base["year"])
            mileage = int(base["mileage"])
            price = int(base["price"])
        else:
            brand, model, base_price = rng.choice(CAR_CATALOG)
            year = rng.choices(
                population=list(range(2010, current_year + 1)),
                weights=[1 + y - 2009 for y in range(2010, current_year + 1)],
                k=1,
            )[0]
            age = max(0, current_year - year)
            mileage = max(0, int(age * rng.randint(7000, 24000) + rng.randint(0, 18000)))
            depreciation = max(0.28, 1.0 - age * 0.055 - mileage / 1_000_000 * 0.24)
            price_noise = rng.uniform(0.88, 1.12)
            price = max(260000, _round_to(base_price * depreciation * price_noise, 10000))

        created_at = _dt(date_to - timedelta(days=rng.randint(45, 520)), rng)
        cars.append(
            {
                "index": i,
                "vin": f"GEN{seed % 10000:04d}{i:08d}",
                "brand": brand,
                "model": model,
                "year": year,
                "mileage": mileage,
                "price": price,
                "status": "available",
                "created_at": created_at.isoformat(),
            }
        )
    return cars


def _generate_clients(rng: random.Random, count: int, *, date_to: date) -> list[dict[str, Any]]:
    clients: list[dict[str, Any]] = []
    used_phones: set[str] = set()

    for i in range(count):
        phone = f"+79{rng.randint(100000000, 999999999)}"
        while phone in used_phones:
            phone = f"+79{rng.randint(100000000, 999999999)}"
        used_phones.add(phone)

        is_female = rng.random() < 0.46
        if is_female:
            first_name = rng.choice(FIRST_NAMES[7:])
            patronymic = rng.choice(PATRONYMICS[6:])
            last_name = rng.choice(LAST_NAMES)
            if last_name.endswith(("ов", "ев", "ин", "ын")):
                last_name = f"{last_name}а"
        else:
            first_name = rng.choice(FIRST_NAMES[:7])
            patronymic = rng.choice(PATRONYMICS[:6])
            last_name = rng.choice(LAST_NAMES)

        created_at = _dt(date_to - timedelta(days=rng.randint(1, 620)), rng)
        clients.append(
            {
                "index": i,
                "full_name": f"{last_name} {first_name} {patronymic}",
                "phone": phone,
                "doc_id": f"{rng.randint(1000, 9999)} {rng.randint(100000, 999999)}",
                "note": rng.choice(CLIENT_NOTES),
                "created_at": created_at.isoformat(),
            }
        )
    return clients


def _deal_probability(car: dict[str, Any], source: str, manager: str, discount_pct: float, touches: int, days_to_close: int, date_to: date) -> float:
    age = max(0, date_to.year - int(car["year"]))
    mileage = int(car["mileage"])
    price = int(car["price"])
    score = 0.35
    score += SOURCE_EFFECT.get(source, 0.0)
    score += MANAGER_EFFECT.get(manager, 0.0)
    score += min(discount_pct, 0.12) * 4.0
    score += min(touches, 8) * 0.055
    score -= max(0, touches - 9) * 0.040
    score -= age * 0.035
    score -= max(0, mileage - 120000) / 280000
    score -= max(0, price - 3_500_000) / 9_500_000
    score -= max(0, days_to_close - 28) * 0.018
    return _clamp(_sigmoid(score), 0.18, 0.88)


def _generate_deals_and_payments(
    rng: random.Random,
    *,
    cars: list[dict[str, Any]],
    clients: list[dict[str, Any]],
    deal_count: int,
    date_from: date,
    date_to: date,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    deals: list[dict[str, Any]] = []
    payments: list[dict[str, Any]] = []
    managers = ["manager", "manager", "manager", "lead", "admin"]
    car_indexes = list(range(len(cars)))
    rng.shuffle(car_indexes)
    total_days = max(1, (date_to - date_from).days)

    for i in range(deal_count):
        car_index = car_indexes[i % len(car_indexes)]
        car = cars[car_index]
        client_index = rng.randrange(len(clients))
        source = _weighted_choice(rng, SOURCES)
        manager = rng.choice(managers)

        active_window = rng.random() < 0.11
        if active_window:
            created_date = date_to - timedelta(days=rng.randint(1, 42))
        else:
            created_date = date_from + timedelta(days=rng.randint(0, total_days))

        list_price = int(car["price"])
        discount_pct = _clamp(abs(rng.gauss(0.035, 0.030)), 0.0, 0.13)
        if source in ("walkin", "partners"):
            discount_pct += rng.uniform(0.000, 0.020)
        discount = _round_to(list_price * discount_pct, 1000)
        sale_price = max(150000, list_price - discount)

        touches_base = {"site": 4, "call": 5, "ads": 3, "walkin": 2, "partners": 3}.get(source, 4)
        touches = max(1, min(18, int(rng.gauss(touches_base, 2.2))))
        days_to_close = max(1, int(rng.gauss(15, 11)))
        close_probability = _deal_probability(car, source, manager, discount / max(1, list_price), touches, days_to_close, date_to)

        if active_window:
            status_code = "in_progress" if rng.random() < 0.72 else "new"
            closed_at = None
            updated_at = _dt(created_date + timedelta(days=min((date_to - created_date).days, rng.randint(0, 8))), rng)
        else:
            status_code = "closed" if rng.random() < close_probability else "canceled"
            closed_date = min(date_to, created_date + timedelta(days=days_to_close))
            closed_at = _dt(closed_date, rng).isoformat()
            updated_at = closed_at

        created_at = _dt(created_date, rng).isoformat()
        deal = {
            "index": i,
            "client_index": client_index,
            "car_index": car_index,
            "manager_username": manager,
            "status_code": status_code,
            "sale_price": sale_price,
            "discount": discount,
            "source": source,
            "touches": touches,
            "created_at": created_at,
            "updated_at": updated_at if isinstance(updated_at, str) else updated_at.isoformat(),
            "closed_at": closed_at,
        }
        deals.append(deal)

        if status_code == "closed":
            deposit = _round_to(sale_price * rng.uniform(0.08, 0.22), 1000)
            payments.append(
                {
                    "deal_index": i,
                    "amount": deposit,
                    "kind": "deposit",
                    "status": "paid",
                    "paid_at": created_at,
                    "note": "аванс",
                }
            )
            payments.append(
                {
                    "deal_index": i,
                    "amount": sale_price - deposit,
                    "kind": "full",
                    "status": "paid",
                    "paid_at": closed_at,
                    "note": "финальный платеж",
                }
            )
            car["status"] = "sold"
        elif status_code == "canceled":
            if rng.random() < 0.22:
                payments.append(
                    {
                        "deal_index": i,
                        "amount": _round_to(sale_price * rng.uniform(0.03, 0.08), 1000),
                        "kind": "deposit",
                        "status": "paid",
                        "paid_at": created_at,
                        "note": "возврат согласуется",
                    }
                )
            car["status"] = "available"
        else:
            if rng.random() < 0.58:
                payments.append(
                    {
                        "deal_index": i,
                        "amount": _round_to(sale_price * rng.uniform(0.05, 0.15), 1000),
                        "kind": "deposit",
                        "status": "paid" if status_code == "in_progress" else "planned",
                        "paid_at": created_at,
                        "note": "предварительный платеж",
                    }
                )
            car["status"] = "reserved"

    return deals, payments


def generate_seed_dataset(config: DatasetConfig | None = None, *, car_rows: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    config = config or DatasetConfig()
    rng = random.Random(config.seed)
    date_to = _parse_date(config.date_to, date.today())
    date_from = _parse_date(config.date_from, date_to - timedelta(days=520))
    car_count = max(config.cars, config.deals + max(20, config.deals // 10))

    cars = _generate_cars(rng, car_count, seed=config.seed, date_to=date_to, base_rows=car_rows)
    clients = _generate_clients(rng, config.clients, date_to=date_to)
    deals, payments = _generate_deals_and_payments(
        rng,
        cars=cars,
        clients=clients,
        deal_count=config.deals,
        date_from=date_from,
        date_to=date_to,
    )

    closed = sum(1 for row in deals if row["status_code"] == "closed")
    canceled = sum(1 for row in deals if row["status_code"] == "canceled")
    active = len(deals) - closed - canceled

    return {
        "meta": {
            "generated_at": datetime.utcnow().isoformat(),
            "seed": config.seed,
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "cars": len(cars),
            "clients": len(clients),
            "deals": len(deals),
            "payments": len(payments),
            "closed_deals": closed,
            "canceled_deals": canceled,
            "active_deals": active,
            "note": "Generated training/demo dataset for the car sales project.",
        },
        "cars": cars,
        "clients": clients,
        "deals": deals,
        "payments": payments,
    }


def write_json_dataset(dataset: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def write_csv_exports(dataset: dict[str, Any], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _write_csv(
        directory / "cars.csv",
        dataset["cars"],
        ["index", "vin", "brand", "model", "year", "mileage", "price", "status", "created_at"],
    )
    _write_csv(
        directory / "clients.csv",
        dataset["clients"],
        ["index", "full_name", "phone", "doc_id", "note", "created_at"],
    )
    _write_csv(
        directory / "deals.csv",
        dataset["deals"],
        [
            "index",
            "client_index",
            "car_index",
            "manager_username",
            "status_code",
            "sale_price",
            "discount",
            "source",
            "touches",
            "created_at",
            "updated_at",
            "closed_at",
        ],
    )
    _write_csv(
        directory / "payments.csv",
        dataset["payments"],
        ["deal_index", "amount", "kind", "status", "paid_at", "note"],
    )

    cars_by_index = {row["index"]: row for row in dataset["cars"]}
    flat_rows: list[dict[str, Any]] = []
    for deal in dataset["deals"]:
        if deal["status_code"] not in ("closed", "canceled"):
            continue
        car = cars_by_index[deal["car_index"]]
        flat_rows.append(
            {
                "deal_index": deal["index"],
                "y": 1 if deal["status_code"] == "closed" else 0,
                "status_code": deal["status_code"],
                "sale_price": deal["sale_price"],
                "discount": deal["discount"],
                "source": deal["source"],
                "touches": deal["touches"],
                "created_at": deal["created_at"],
                "closed_at": deal["closed_at"],
                "manager_username": deal["manager_username"],
                "car_brand": car["brand"],
                "car_model": car["model"],
                "car_year": car["year"],
                "car_mileage": car["mileage"],
            }
        )
    _write_csv(
        directory / "ml_training_deals.csv",
        flat_rows,
        [
            "deal_index",
            "y",
            "status_code",
            "sale_price",
            "discount",
            "source",
            "touches",
            "created_at",
            "closed_at",
            "manager_username",
            "car_brand",
            "car_model",
            "car_year",
            "car_mileage",
        ],
    )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate demo/training dataset for the car sales project.")
    parser.add_argument("--out", type=Path, default=STORAGE_DIR / "seed.json", help="JSON seed output path.")
    parser.add_argument("--csv-dir", type=Path, default=STORAGE_DIR / "generated_dataset", help="CSV export directory.")
    parser.add_argument("--cars", type=int, default=DatasetConfig.cars)
    parser.add_argument("--clients", type=int, default=DatasetConfig.clients)
    parser.add_argument("--deals", type=int, default=DatasetConfig.deals)
    parser.add_argument("--seed", type=int, default=DatasetConfig.seed)
    parser.add_argument("--date-from", default=DatasetConfig.date_from)
    parser.add_argument("--date-to", default=DatasetConfig.date_to)
    parser.add_argument("--cardekho-csv", type=Path, default=None, help="Optional CarDekho CSV file to use as car source.")
    parser.add_argument("--price-factor", type=float, default=1.0, help="Multiplier for prices imported from CarDekho CSV.")
    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    car_rows = None
    if args.cardekho_csv:
        car_rows = load_cardekho_cars(args.cardekho_csv, limit=max(args.cars, args.deals), price_factor=args.price_factor)
        if not car_rows:
            raise SystemExit(f"No valid cars found in {args.cardekho_csv}")

    dataset = generate_seed_dataset(
        DatasetConfig(
            cars=args.cars,
            clients=args.clients,
            deals=args.deals,
            seed=args.seed,
            date_from=args.date_from,
            date_to=args.date_to,
        ),
        car_rows=car_rows,
    )
    write_json_dataset(dataset, args.out)
    write_csv_exports(dataset, args.csv_dir)
    print(json.dumps(dataset["meta"], ensure_ascii=False, indent=2))
    print(f"JSON: {args.out}")
    print(f"CSV:  {args.csv_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
