from __future__ import annotations

import csv
import json
import math
import random
import tempfile
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))

from dataset_generator import (
    DatasetConfig,
    _clamp,
    _dt,
    _parse_date,
    _round_to,
    _sigmoid,
    _split_car_name,
    _to_int,
    _weighted_choice,
    _generate_cars,
    _generate_clients,
    _generate_deals_and_payments,
    _deal_probability,
    generate_seed_dataset,
    write_json_dataset,
    write_csv_exports,
    _write_csv,
    load_cardekho_cars,
    CAR_CATALOG,
    SOURCES,
    SOURCE_EFFECT,
    MANAGER_EFFECT,
)


class TestParseDate:
    def test_none_returns_fallback(self):
        fb = date(2025, 6, 1)
        assert _parse_date(None, fb) == fb

    def test_empty_string_returns_fallback(self):
        fb = date(2025, 1, 15)
        assert _parse_date("", fb) == fb

    def test_valid_iso_date(self):
        assert _parse_date("2025-03-20", date.today()) == date(2025, 3, 20)

    def test_another_valid_date(self):
        assert _parse_date("2010-12-31", date.today()) == date(2010, 12, 31)


class TestDt:
    def test_returns_datetime_on_given_date(self):
        rng = random.Random(42)
        d = date(2025, 5, 10)
        result = _dt(d, rng)
        assert isinstance(result, datetime)
        assert result.date() == d

    def test_hour_in_range(self):
        rng = random.Random(0)
        d = date(2025, 1, 1)
        for _ in range(50):
            result = _dt(d, rng)
            assert 9 <= result.hour <= 19

    def test_minute_is_rounded(self):
        rng = random.Random(99)
        d = date(2025, 6, 15)
        for _ in range(50):
            result = _dt(d, rng)
            assert result.minute in (0, 10, 20, 30, 40, 50)


class TestWeightedChoice:
    def test_returns_one_of_items(self):
        items = [("a", 0.5), ("b", 0.3), ("c", 0.2)]
        rng = random.Random(42)
        result = _weighted_choice(rng, items)
        assert result in ("a", "b", "c")

    def test_deterministic_with_seed(self):
        items = [("x", 0.9), ("y", 0.1)]
        r1 = _weighted_choice(random.Random(7), items)
        r2 = _weighted_choice(random.Random(7), items)
        assert r1 == r2

    def test_single_item(self):
        result = _weighted_choice(random.Random(0), [("only", 1.0)])
        assert result == "only"


class TestRoundTo:
    def test_round_to_1000(self):
        assert _round_to(1500, 1000) == 2000

    def test_round_to_10000(self):
        assert _round_to(2_450_000, 10000) == 2_450_000
        assert _round_to(2_455_000, 10000) == 2_460_000

    def test_exact_value(self):
        assert _round_to(3000, 1000) == 3000

    def test_small_step(self):
        assert _round_to(7, 5) == 5
        assert _round_to(8, 5) == 10


class TestSigmoid:
    def test_zero(self):
        assert _sigmoid(0.0) == pytest.approx(0.5, abs=1e-9)

    def test_large_positive(self):
        assert _sigmoid(10.0) == pytest.approx(1.0, abs=1e-4)

    def test_large_negative(self):
        assert _sigmoid(-10.0) == pytest.approx(0.0, abs=1e-4)

    def test_symmetry(self):
        assert _sigmoid(2.0) + _sigmoid(-2.0) == pytest.approx(1.0, abs=1e-9)


class TestClamp:
    def test_within_range(self):
        assert _clamp(0.5, 0.0, 1.0) == 0.5

    def test_below_low(self):
        assert _clamp(-1.0, 0.0, 1.0) == 0.0

    def test_above_high(self):
        assert _clamp(2.0, 0.0, 1.0) == 1.0

    def test_at_boundary(self):
        assert _clamp(0.0, 0.0, 1.0) == 0.0
        assert _clamp(1.0, 0.0, 1.0) == 1.0


class TestSplitCarName:
    def test_normal_name(self):
        assert _split_car_name("Toyota Camry") == ("Toyota", "Camry")

    def test_multi_word_model(self):
        brand, model = _split_car_name("Mercedes-Benz E-Class")
        assert brand == "Mercedes-Benz"
        assert model == "E-Class"

    def test_empty_string(self):
        brand, model = _split_car_name("")
        assert brand == ""
        assert model == "Model"

    def test_single_word(self):
        brand, model = _split_car_name("Toyota")
        assert brand == "Toyota"
        assert model == "Model"

    def test_with_comma(self):
        brand, model = _split_car_name("BMW,3 Series")
        assert brand == "BMW"
        assert model == "3 Series"


class TestToInt:
    def test_none(self):
        assert _to_int(None) == 0

    def test_none_with_default(self):
        assert _to_int(None, 42) == 42

    def test_integer_string(self):
        assert _to_int("12345") == 12345

    def test_float_string(self):
        assert _to_int("12345.67") == 12345

    def test_with_commas(self):
        assert _to_int("1,234,567") == 1234567

    def test_with_spaces(self):
        assert _to_int("  100 ") == 100

    def test_empty_string(self):
        assert _to_int("") == 0

    def test_invalid_string(self):
        assert _to_int("abc") == 0

    def test_invalid_with_default(self):
        assert _to_int("abc", 99) == 99


class TestDatasetConfig:
    def test_defaults(self):
        cfg = DatasetConfig()
        assert cfg.cars == 260
        assert cfg.clients == 180
        assert cfg.deals == 240
        assert cfg.seed == 42
        assert cfg.date_from == "2025-01-01"
        assert cfg.date_to is None

    def test_custom_values(self):
        cfg = DatasetConfig(cars=10, clients=5, deals=8, seed=99, date_from="2024-01-01", date_to="2024-12-31")
        assert cfg.cars == 10
        assert cfg.deals == 8
        assert cfg.seed == 99

    def test_frozen(self):
        cfg = DatasetConfig()
        with pytest.raises(AttributeError):
            cfg.cars = 100


class TestGenerateCars:
    def test_correct_count(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 10, seed=42, date_to=date(2025, 6, 1))
        assert len(cars) == 10

    def test_car_fields(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 5, seed=42, date_to=date(2025, 6, 1))
        for car in cars:
            assert "vin" in car
            assert "brand" in car
            assert "model" in car
            assert "year" in car
            assert "mileage" in car
            assert "price" in car
            assert "status" in car
            assert "created_at" in car
            assert car["status"] == "available"
            assert car["mileage"] >= 0
            assert car["price"] > 0
            assert 2010 <= car["year"] <= 2026

    def test_deterministic(self):
        cars1 = _generate_cars(random.Random(42), 5, seed=42, date_to=date(2025, 6, 1))
        cars2 = _generate_cars(random.Random(42), 5, seed=42, date_to=date(2025, 6, 1))
        assert cars1 == cars2

    def test_with_base_rows(self):
        base = [{"brand": "Tesla", "model": "Model 3", "year": 2023, "mileage": 5000, "price": 4000000}]
        rng = random.Random(42)
        cars = _generate_cars(rng, 3, seed=42, date_to=date(2025, 6, 1), base_rows=base)
        assert cars[0]["brand"] == "Tesla"
        assert cars[0]["model"] == "Model 3"
        assert len(cars) == 3

    def test_vin_format(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 3, seed=42, date_to=date(2025, 6, 1))
        for car in cars:
            assert car["vin"].startswith("GEN")


class TestGenerateClients:
    def test_correct_count(self):
        rng = random.Random(42)
        clients = _generate_clients(rng, 15, date_to=date(2025, 6, 1))
        assert len(clients) == 15

    def test_unique_phones(self):
        rng = random.Random(42)
        clients = _generate_clients(rng, 50, date_to=date(2025, 6, 1))
        phones = [c["phone"] for c in clients]
        assert len(phones) == len(set(phones))

    def test_client_fields(self):
        rng = random.Random(42)
        clients = _generate_clients(rng, 5, date_to=date(2025, 6, 1))
        for c in clients:
            assert "full_name" in c
            assert "phone" in c
            assert "doc_id" in c
            assert "note" in c
            assert "created_at" in c
            assert c["phone"].startswith("+79")

    def test_deterministic(self):
        c1 = _generate_clients(random.Random(42), 5, date_to=date(2025, 6, 1))
        c2 = _generate_clients(random.Random(42), 5, date_to=date(2025, 6, 1))
        assert c1 == c2


class TestDealProbability:
    def test_returns_float(self):
        car = {"year": 2020, "mileage": 50000, "price": 2000000}
        p = _deal_probability(car, "site", "manager", 0.05, 3, 10, date(2025, 6, 1))
        assert isinstance(p, float)

    def test_clamped_range(self):
        car = {"year": 2020, "mileage": 50000, "price": 2000000}
        for source in ("site", "call", "ads", "walkin", "partners"):
            for mgr in ("manager", "lead", "admin"):
                p = _deal_probability(car, source, mgr, 0.05, 3, 10, date(2025, 6, 1))
                assert 0.18 <= p <= 0.88

    def test_walkin_higher_than_ads(self):
        car = {"year": 2020, "mileage": 50000, "price": 2000000}
        p_walkin = _deal_probability(car, "walkin", "manager", 0.05, 3, 10, date(2025, 6, 1))
        p_ads = _deal_probability(car, "ads", "manager", 0.05, 3, 10, date(2025, 6, 1))
        assert p_walkin > p_ads

    def test_more_discount_higher_probability(self):
        car = {"year": 2020, "mileage": 50000, "price": 2000000}
        p_low = _deal_probability(car, "site", "manager", 0.01, 3, 10, date(2025, 6, 1))
        p_high = _deal_probability(car, "site", "manager", 0.10, 3, 10, date(2025, 6, 1))
        assert p_high > p_low


class TestGenerateDealsAndPayments:
    def test_correct_deal_count(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 30, seed=42, date_to=date(2025, 6, 1))
        clients = _generate_clients(random.Random(42), 20, date_to=date(2025, 6, 1))
        deals, payments = _generate_deals_and_payments(
            random.Random(42),
            cars=cars,
            clients=clients,
            deal_count=20,
            date_from=date(2025, 1, 1),
            date_to=date(2025, 6, 1),
        )
        assert len(deals) == 20

    def test_deals_have_payments(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 30, seed=42, date_to=date(2025, 6, 1))
        clients = _generate_clients(random.Random(42), 20, date_to=date(2025, 6, 1))
        deals, payments = _generate_deals_and_payments(
            random.Random(42),
            cars=cars,
            clients=clients,
            deal_count=20,
            date_from=date(2025, 1, 1),
            date_to=date(2025, 6, 1),
        )
        assert len(payments) > 0

    def test_closed_deals_have_two_payments(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 60, seed=42, date_to=date(2025, 6, 1))
        clients = _generate_clients(random.Random(42), 30, date_to=date(2025, 6, 1))
        deals, payments = _generate_deals_and_payments(
            random.Random(42),
            cars=cars,
            clients=clients,
            deal_count=50,
            date_from=date(2025, 1, 1),
            date_to=date(2025, 6, 1),
        )
        closed_indexes = {d["index"] for d in deals if d["status_code"] == "closed"}
        for idx in closed_indexes:
            related = [p for p in payments if p["deal_index"] == idx]
            assert len(related) == 2
            kinds = {p["kind"] for p in related}
            assert "deposit" in kinds
            assert "full" in kinds

    def test_valid_statuses(self):
        rng = random.Random(42)
        cars = _generate_cars(rng, 30, seed=42, date_to=date(2025, 6, 1))
        clients = _generate_clients(random.Random(42), 20, date_to=date(2025, 6, 1))
        deals, _ = _generate_deals_and_payments(
            random.Random(42),
            cars=cars,
            clients=clients,
            deal_count=20,
            date_from=date(2025, 1, 1),
            date_to=date(2025, 6, 1),
        )
        valid_statuses = {"new", "in_progress", "closed", "canceled"}
        for d in deals:
            assert d["status_code"] in valid_statuses


class TestGenerateSeedDataset:
    def test_structure(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        assert "meta" in ds
        assert "cars" in ds
        assert "clients" in ds
        assert "deals" in ds
        assert "payments" in ds

    def test_meta_fields(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        meta = ds["meta"]
        assert "generated_at" in meta
        assert meta["seed"] == 1
        assert meta["deals"] == 8
        assert meta["clients"] == 5

    def test_deal_count_matches(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        assert len(ds["deals"]) == 8

    def test_client_count_matches(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        assert len(ds["clients"]) == 5

    def test_deterministic(self):
        ds1 = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=42))
        ds2 = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=42))
        assert ds1["deals"] == ds2["deals"]
        assert ds1["clients"] == ds2["clients"]

    def test_closed_canceled_active_sum(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        meta = ds["meta"]
        assert meta["closed_deals"] + meta["canceled_deals"] + meta["active_deals"] == meta["deals"]


class TestWriteJsonDataset:
    def test_writes_valid_json(self):
        ds = generate_seed_dataset(DatasetConfig(cars=5, clients=3, deals=4, seed=1))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_seed.json"
            write_json_dataset(ds, path)
            assert path.exists()
            loaded = json.loads(path.read_text(encoding="utf-8"))
            assert loaded["meta"]["seed"] == 1
            assert len(loaded["deals"]) == 4

    def test_creates_parent_dirs(self):
        ds = generate_seed_dataset(DatasetConfig(cars=5, clients=3, deals=4, seed=1))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nested" / "dir" / "seed.json"
            write_json_dataset(ds, path)
            assert path.exists()


class TestWriteCsvExports:
    def test_creates_all_csv_files(self):
        ds = generate_seed_dataset(DatasetConfig(cars=10, clients=5, deals=8, seed=1))
        with tempfile.TemporaryDirectory() as tmp:
            csv_dir = Path(tmp) / "csv_out"
            write_csv_exports(ds, csv_dir)
            assert (csv_dir / "cars.csv").exists()
            assert (csv_dir / "clients.csv").exists()
            assert (csv_dir / "deals.csv").exists()
            assert (csv_dir / "payments.csv").exists()
            assert (csv_dir / "ml_training_deals.csv").exists()

    def test_cars_csv_content(self):
        ds = generate_seed_dataset(DatasetConfig(cars=5, clients=3, deals=4, seed=1))
        with tempfile.TemporaryDirectory() as tmp:
            csv_dir = Path(tmp) / "csv_out"
            write_csv_exports(ds, csv_dir)
            with (csv_dir / "cars.csv").open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            assert len(rows) > 0
            assert "brand" in rows[0]
            assert "vin" in rows[0]

    def test_ml_training_deals_only_closed_canceled(self):
        ds = generate_seed_dataset(DatasetConfig(cars=20, clients=10, deals=30, seed=1))
        with tempfile.TemporaryDirectory() as tmp:
            csv_dir = Path(tmp) / "csv_out"
            write_csv_exports(ds, csv_dir)
            with (csv_dir / "ml_training_deals.csv").open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            for row in rows:
                assert row["status_code"] in ("closed", "canceled")
                assert row["y"] in ("0", "1")


class TestWriteCsv:
    def test_basic_write(self):
        rows = [{"a": 1, "b": "x"}, {"a": 2, "b": "y"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            _write_csv(path, rows, ["a", "b"])
            with path.open("r", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                result = list(reader)
            assert len(result) == 2
            assert result[0]["a"] == "1"
            assert result[1]["b"] == "y"


class TestLoadCardekhoCars:
    def test_parses_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "cars.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["name", "year", "selling_price", "km_driven"])
                writer.writeheader()
                writer.writerow({"name": "Toyota Camry", "year": "2020", "selling_price": "2500000", "km_driven": "30000"})
                writer.writerow({"name": "Kia Rio", "year": "2019", "selling_price": "1200000", "km_driven": "50000"})
            result = load_cardekho_cars(csv_path, limit=10)
            assert len(result) == 2
            assert result[0]["brand"] == "Toyota"
            assert result[0]["model"] == "Camry"

    def test_respects_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "cars.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["name", "year", "selling_price", "km_driven"])
                writer.writeheader()
                for i in range(10):
                    writer.writerow({"name": f"Brand{i} Model{i}", "year": "2020", "selling_price": "1000000", "km_driven": "10000"})
            result = load_cardekho_cars(csv_path, limit=3)
            assert len(result) == 3

    def test_skips_invalid_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "cars.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["name", "year", "selling_price", "km_driven"])
                writer.writeheader()
                writer.writerow({"name": "", "year": "2020", "selling_price": "1000000", "km_driven": "10000"})
                writer.writerow({"name": "Good Car", "year": "2020", "selling_price": "0", "km_driven": "10000"})
                writer.writerow({"name": "Valid Car", "year": "2020", "selling_price": "1000000", "km_driven": "10000"})
            result = load_cardekho_cars(csv_path, limit=10)
            assert len(result) == 1
            assert result[0]["brand"] == "Valid"

    def test_price_factor(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "cars.csv"
            with csv_path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["name", "year", "selling_price", "km_driven"])
                writer.writeheader()
                writer.writerow({"name": "Toyota Camry", "year": "2020", "selling_price": "1000000", "km_driven": "10000"})
            result_1x = load_cardekho_cars(csv_path, limit=10, price_factor=1.0)
            result_2x = load_cardekho_cars(csv_path, limit=10, price_factor=2.0)
            assert result_2x[0]["price"] > result_1x[0]["price"]
