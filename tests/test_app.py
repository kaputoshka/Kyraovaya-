from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app import (
    resolve_repo_path,
    parse_date,
    must,
    hash_password,
    verify_password,
    make_token,
    now_utc,
    get_user_roles,
    user_permissions,
    parse_seed_datetime,
    prepare_features,
    save_metrics,
    load_metrics,
    METRICS_PATH,
    JWT_SECRET,
    JWT_ALG,
    CarIn,
    ClientIn,
    DealCreateIn,
    PaymentCreateIn,
    LoginIn,
    UserCreateIn,
    UserUpdateIn,
    RoleCreateIn,
    RoleUpdateIn,
    DealStatusChangeIn,
    TokenOut,
    UserOut,
    CarOut,
    ClientOut,
    DealOut,
    PaymentOut,
    ReportSummaryOut,
    AiTrainOut,
    AiPredictOut,
    AuditOut,
    PermissionOut,
    DealStatusOut,
    RoleOut,
)

from jose import jwt
import pandas as pd


class TestResolveRepoPath:
    def test_empty_returns_default(self):
        from app import ROOT_DIR
        result = resolve_repo_path("", "server/storage/model.joblib")
        assert result == ROOT_DIR / "server/storage/model.joblib"

    def test_relative_path(self):
        from app import ROOT_DIR
        result = resolve_repo_path("data/file.json", "default.json")
        assert result == ROOT_DIR / "data/file.json"

    def test_absolute_path(self):
        result = resolve_repo_path("/tmp/absolute/path.json", "default.json")
        assert result == Path("/tmp/absolute/path.json")


class TestParseDate:
    def test_none_returns_none(self):
        assert parse_date(None) is None

    def test_empty_returns_none(self):
        assert parse_date("") is None

    def test_valid_date(self):
        result = parse_date("2025-03-15")
        assert result == date(2025, 3, 15)

    def test_invalid_date_raises(self):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            parse_date("not-a-date")
        assert exc_info.value.status_code == 400


class TestMust:
    def test_true_passes(self):
        must(True, 400, "should not raise")

    def test_false_raises(self):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            must(False, 404, "Not found")
        assert exc_info.value.status_code == 404
        assert "Not found" in exc_info.value.detail

    def test_false_with_403(self):
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc_info:
            must(False, 403, "Forbidden")
        assert exc_info.value.status_code == 403


class TestPasswordHashing:
    def test_hash_and_verify(self):
        pw = "my_secret_password"
        hashed = hash_password(pw)
        assert hashed != pw
        assert verify_password(pw, hashed) is True

    def test_wrong_password(self):
        hashed = hash_password("correct")
        assert verify_password("wrong", hashed) is False

    def test_different_hashes(self):
        h1 = hash_password("same")
        h2 = hash_password("same")
        assert h1 != h2  # bcrypt produces different salts


class TestMakeToken:
    def test_returns_string(self):
        token = make_token(42)
        assert isinstance(token, str)
        assert len(token) > 0

    def test_contains_user_id(self):
        token = make_token(123)
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        assert payload["sub"] == "123"

    def test_has_expiration(self):
        token = make_token(1)
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        assert "exp" in payload


class TestNowUtc:
    def test_returns_datetime(self):
        result = now_utc()
        assert isinstance(result, datetime)

    def test_approximately_now(self):
        before = datetime.utcnow()
        result = now_utc()
        after = datetime.utcnow()
        assert before <= result <= after


class TestGetUserRoles:
    def test_returns_role_names(self):
        mock_role1 = MagicMock()
        mock_role1.name = "admin"
        mock_role2 = MagicMock()
        mock_role2.name = "manager"
        mock_user = MagicMock()
        mock_user.roles = [mock_role1, mock_role2]
        result = get_user_roles(mock_user)
        assert result == ["admin", "manager"]

    def test_empty_roles(self):
        mock_user = MagicMock()
        mock_user.roles = []
        assert get_user_roles(mock_user) == []


class TestUserPermissions:
    def test_collects_from_all_roles(self):
        perm1 = MagicMock()
        perm1.code = "cars:read"
        perm2 = MagicMock()
        perm2.code = "deals:write"
        perm3 = MagicMock()
        perm3.code = "cars:read"  # duplicate

        role1 = MagicMock()
        role1.permissions = [perm1, perm2]
        role2 = MagicMock()
        role2.permissions = [perm3]

        user = MagicMock()
        user.roles = [role1, role2]
        result = user_permissions(user)
        assert result == {"cars:read", "deals:write"}

    def test_no_permissions(self):
        role = MagicMock()
        role.permissions = []
        user = MagicMock()
        user.roles = [role]
        assert user_permissions(user) == set()


class TestParseSeedDatetime:
    def test_none_returns_none(self):
        assert parse_seed_datetime(None) is None

    def test_empty_returns_none(self):
        assert parse_seed_datetime("") is None

    def test_valid_iso(self):
        result = parse_seed_datetime("2025-06-15T10:30:00")
        assert isinstance(result, datetime)
        assert result.year == 2025
        assert result.month == 6

    def test_invalid_returns_none(self):
        assert parse_seed_datetime("not-a-datetime") is None


class TestPrepareFeatures:
    def test_splits_x_and_y(self):
        df = pd.DataFrame({
            "deal_id": [1, 2, 3],
            "sale_price": [100.0, 200.0, 300.0],
            "discount": [10.0, 20.0, 30.0],
            "source": ["site", "call", "site"],
            "touches": [3, 5, 2],
            "days_to_close": [10, 20, 5],
            "manager_id": [1, 2, 1],
            "car_year": [2020, 2019, 2021],
            "car_mileage": [50000, 80000, 20000],
            "car_brand": ["Toyota", "Kia", "Toyota"],
            "car_model": ["Camry", "Rio", "RAV4"],
            "y": [1, 0, 1],
        })
        X, y = prepare_features(df)
        assert "y" not in X.columns
        assert "deal_id" not in X.columns
        assert len(y) == 3
        assert y.tolist() == [1, 0, 1]

    def test_dummies_created(self):
        df = pd.DataFrame({
            "deal_id": [1, 2],
            "sale_price": [100.0, 200.0],
            "discount": [10.0, 20.0],
            "source": ["site", "call"],
            "touches": [3, 5],
            "days_to_close": [10, 20],
            "manager_id": [1, 2],
            "car_year": [2020, 2019],
            "car_mileage": [50000, 80000],
            "car_brand": ["Toyota", "Kia"],
            "car_model": ["Camry", "Rio"],
            "y": [1, 0],
        })
        X, y = prepare_features(df)
        # drop_first=True, so one of each categorical is dropped
        assert X.shape[1] > 5


class TestSaveAndLoadMetrics:
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            metrics_path = Path(tmp) / "metrics.json"
            with patch("app.METRICS_PATH", metrics_path):
                metrics = {"accuracy": 0.85, "f1": 0.78}
                save_metrics(metrics)
                result = load_metrics()
                assert result["accuracy"] == 0.85
                assert result["f1"] == 0.78

    def test_load_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            metrics_path = Path(tmp) / "nonexistent.json"
            with patch("app.METRICS_PATH", metrics_path):
                assert load_metrics() is None


class TestPydanticModels:
    """Validate that Pydantic schemas accept valid data and reject invalid."""

    def test_car_in_valid(self):
        car = CarIn(brand="Toyota", model="Camry", year=2020, mileage=50000, price=2500000.0)
        assert car.brand == "Toyota"

    def test_car_in_year_too_low(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            CarIn(brand="X", model="Y", year=1900, mileage=0, price=100.0)

    def test_car_in_price_zero(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            CarIn(brand="X", model="Y", year=2020, mileage=0, price=0)

    def test_client_in_valid(self):
        client = ClientIn(full_name="Ivan Ivanov", phone="+79001234567")
        assert client.full_name == "Ivan Ivanov"

    def test_client_in_name_too_short(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            ClientIn(full_name="A", phone="+79001234567")

    def test_login_in_valid(self):
        login = LoginIn(username="admin", password="admin")
        assert login.username == "admin"

    def test_login_in_short_username(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            LoginIn(username="ab", password="admin")

    def test_login_in_short_password(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            LoginIn(username="admin", password="ab")

    def test_deal_create_in_valid(self):
        deal = DealCreateIn(client_id=1, car_id=1, sale_price=1000000.0, discount=50000.0)
        assert deal.source == "unknown"
        assert deal.touches == 1

    def test_deal_create_in_negative_discount(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            DealCreateIn(client_id=1, car_id=1, sale_price=1000000.0, discount=-100.0)

    def test_payment_create_in_valid(self):
        p = PaymentCreateIn(deal_id=1, amount=50000.0)
        assert p.kind == "deposit"
        assert p.status == "paid"

    def test_payment_create_in_zero_amount(self):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):
            PaymentCreateIn(deal_id=1, amount=0)

    def test_user_create_in_valid(self):
        u = UserCreateIn(username="testuser", password="testpass")
        assert u.role_names == []

    def test_user_update_in_optional_fields(self):
        u = UserUpdateIn()
        assert u.full_name is None
        assert u.is_active is None
        assert u.password is None
        assert u.role_names is None

    def test_role_create_in_valid(self):
        r = RoleCreateIn(name="viewer", title="Viewer Role")
        assert r.permission_codes == []

    def test_deal_status_change_in_valid(self):
        s = DealStatusChangeIn(status_code="closed")
        assert s.status_code == "closed"

    def test_token_out(self):
        t = TokenOut(access_token="abc", user_id=1, username="admin", roles=["admin"])
        assert t.token_type == "bearer"

    def test_report_summary_out(self):
        r = ReportSummaryOut(
            date_from=date(2025, 1, 1),
            date_to=date(2025, 6, 1),
            deals_total=100,
            deals_closed=50,
            revenue=5000000.0,
            avg_check=100000.0,
        )
        assert r.deals_total == 100

    def test_ai_train_out(self):
        a = AiTrainOut(trained=True, samples=100, features=10, metrics={"accuracy": 0.9}, model_path="/tmp/model")
        assert a.trained is True

    def test_ai_predict_out(self):
        p = AiPredictOut(deal_id=1, probability_close=0.75, level="high", used_features={"a": 1})
        assert p.level == "high"

    def test_audit_out(self):
        a = AuditOut(id=1, created_at=datetime.utcnow(), action="CREATE", entity="Car")
        assert a.action == "CREATE"

    def test_permission_out(self):
        p = PermissionOut(code="cars:read", title="Read cars")
        assert p.code == "cars:read"

    def test_deal_status_out(self):
        d = DealStatusOut(code="new", title="New", is_active=True)
        assert d.is_active is True

    def test_role_out(self):
        r = RoleOut(id=1, name="admin", title="Admin", permissions=["cars:read"])
        assert r.permissions == ["cars:read"]

    def test_car_out(self):
        c = CarOut(id=1, brand="Toyota", model="Camry", year=2020, mileage=50000, price=2500000.0, status="available", created_at=datetime.utcnow())
        assert c.status == "available"

    def test_client_out(self):
        c = ClientOut(id=1, full_name="Ivan", phone="+79001234567", created_at=datetime.utcnow())
        assert c.phone == "+79001234567"

    def test_deal_out(self):
        d = DealOut(id=1, client_id=1, car_id=1, manager_id=1, status_code="new", sale_price=1000000.0, discount=0.0, source="site", touches=1, created_at=datetime.utcnow(), updated_at=datetime.utcnow())
        assert d.status_code == "new"

    def test_payment_out(self):
        p = PaymentOut(id=1, deal_id=1, amount=50000.0, kind="deposit", status="paid", paid_at=datetime.utcnow())
        assert p.kind == "deposit"

    def test_user_out(self):
        u = UserOut(id=1, username="admin", is_active=True, roles=["admin"])
        assert u.is_active is True
