"""
Acceptance tests for quotas, atomic reservations, dynamic admin limits,
premium expiration, group authorization, callback protection, force-sub, and queue behavior.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import database as db_mod
import services.group_auth as group_auth_mod
import services.queue as queue_mod
import services.quota as quota_mod
import services.subscription as sub_mod
import utils.limits as limits_mod
import utils.permissions as perm_mod
from pyrogram.enums import ChatMemberStatus, ChatType
from tests.fakes import FakeDB


@pytest.fixture
def fake_db(monkeypatch):
    fdb = FakeDB()
    monkeypatch.setattr(db_mod, "db", fdb)
    monkeypatch.setattr(quota_mod, "db", fdb)
    monkeypatch.setattr(limits_mod, "db", fdb)
    monkeypatch.setattr(perm_mod, "db", fdb)
    monkeypatch.setattr(group_auth_mod, "db", fdb)
    monkeypatch.setattr(sub_mod, "db", fdb)
    monkeypatch.setattr(queue_mod, "db", fdb)
    return fdb


@pytest.mark.asyncio
async def test_free_user_5_daily_jobs_and_6th_rejected(fake_db):
    await fake_db.ensure_user(1001, "alice", "Alice")

    # 5 accepted jobs succeed
    for i in range(5):
        jid = f"job_{i}"
        await fake_db.create_job({"job_id": jid, "user_id": 1001, "status": "configuring"})
        ok, _, err = await quota_mod.reserve_quota_for_job(jid, 1001)
        assert ok is True, err

        # Duplicate reservation on same job_id must not consume an extra slot
        ok_dup, _, _ = await quota_mod.reserve_quota_for_job(jid, 1001)
        assert ok_dup is True

    # 6th job is rejected
    await fake_db.create_job({"job_id": "job_6", "user_id": 1001, "status": "configuring"})
    ok6, _, err6 = await quota_mod.reserve_quota_for_job("job_6", 1001)
    assert ok6 is False
    assert "Daily Quota Reached" in err6


@pytest.mark.asyncio
async def test_quota_released_on_prestart_cancellation_only_once(fake_db):
    await fake_db.ensure_user(1002, "bob", "Bob")
    await fake_db.create_job({"job_id": "j_pre", "user_id": 1002, "status": "queued"})
    ok, _, _ = await quota_mod.reserve_quota_for_job("j_pre", 1002)
    assert ok is True

    usage = await fake_db.get_daily_usage(1002)
    assert usage["accepted_jobs"] == 1

    # Release before processing starts
    released = await quota_mod.release_quota_if_prestart("j_pre")
    assert released is True
    # Calling release again must be a no-op
    released_again = await quota_mod.release_quota_if_prestart("j_pre")
    assert released_again is False

    usage_after = await fake_db.get_daily_usage(1002)
    assert usage_after["accepted_jobs"] == 0
    assert usage_after["cancelled_jobs"] == 1


@pytest.mark.asyncio
async def test_admin_changes_limits_dynamically_and_premium_benefits(fake_db):
    await fake_db.ensure_user(2001, "free_u", "Free")
    await fake_db.ensure_user(2002, "prem_u", "Prem")
    await fake_db.set_user_premium(2002, enabled=True, days=30)

    lim_free = await limits_mod.get_effective_limits(2001)
    lim_prem = await limits_mod.get_effective_limits(2002)
    assert lim_free.daily_limit == 5
    assert lim_free.max_file_size_mb == 1800
    assert lim_prem.daily_limit == 0  # Unlimited
    assert lim_prem.queue_priority < lim_free.queue_priority

    # Admin raises free limit to 12 and batch size to 8 dynamically
    await fake_db.update_admin_settings({"free_daily_limit": 12, "free_batch_limit": 8})
    lim_free_new = await limits_mod.get_effective_limits(2001)
    assert lim_free_new.daily_limit == 12
    assert lim_free_new.max_batch_size == 8

    # Expired premium downgrades automatically
    fake_db.users[2002]["premium_expiry"] = datetime.now(timezone.utc) - timedelta(minutes=5)
    lim_prem_expired = await limits_mod.get_effective_limits(2002)
    assert lim_prem_expired.tier == "free"


@pytest.mark.asyncio
async def test_group_authorization_and_member_isolation(fake_db):
    msg_unauth = SimpleNamespace(
        chat=SimpleNamespace(id=-100999, type=ChatType.SUPERGROUP),
        from_user=SimpleNamespace(id=3001),
    )
    ok, _, err = await group_auth_mod.check_group_access(msg_unauth, "encode")
    assert ok is False
    assert "Not Authorized" in err

    # Authorize group
    await fake_db.authorize_group(-100999, "Test Group", authorized_by=999)
    ok2, grp_doc, _ = await group_auth_mod.check_group_access(msg_unauth, "encode")
    assert ok2 is True
    assert grp_doc is not None and grp_doc["authorized"] is True

    # Separate group members have separate usage records
    await fake_db.ensure_user(3001)
    await fake_db.ensure_user(3002)
    await fake_db.create_job({"job_id": "g1", "user_id": 3001, "group_id": -100999, "status": "queued"})
    await quota_mod.reserve_quota_for_job("g1", 3001, group_doc=grp_doc)

    u1 = await fake_db.get_daily_usage(3001)
    u2 = await fake_db.get_daily_usage(3002)
    assert u1["accepted_jobs"] == 1
    assert u2["accepted_jobs"] == 0


@pytest.mark.asyncio
async def test_callback_owner_protection(fake_db):
    answered = []

    async def fake_answer(text="", show_alert=False):
        answered.append((text, show_alert))

    query_other = SimpleNamespace(
        from_user=SimpleNamespace(id=4002),
        answer=fake_answer,
    )
    allowed = await perm_mod.verify_callback_owner(query_other, owner_user_id=4001)
    assert allowed is False
    assert answered and answered[0][1] is True

    query_owner = SimpleNamespace(
        from_user=SimpleNamespace(id=4001),
        answer=fake_answer,
    )
    assert await perm_mod.verify_callback_owner(query_owner, owner_user_id=4001) is True


@pytest.mark.asyncio
async def test_force_subscription_never_passes_on_api_error(fake_db):
    await fake_db.ensure_user(5001)
    await fake_db.update_admin_settings(
        {"force_subscription_settings": {"enabled": True, "message": "Join!"}}
    )
    await fake_db.add_force_sub_channel(-100111, "Updates", "https://t.me/updates", 999)

    # Case 1: API raises error -> must fail closed (passed=False)
    client_err = SimpleNamespace(get_chat_member=AsyncMock(side_effect=RuntimeError("API down")))
    passed, missing, _ = await sub_mod.check_user_subscriptions(client_err, 5001)
    assert passed is False
    assert len(missing) == 1

    # Case 2: User is MEMBER -> passed=True
    client_ok = SimpleNamespace(
        get_chat_member=AsyncMock(return_value=SimpleNamespace(status=ChatMemberStatus.MEMBER))
    )
    passed_ok, missing_ok, _ = await sub_mod.check_user_subscriptions(client_ok, 5001)
    assert passed_ok is True
    assert missing_ok == []


@pytest.mark.asyncio
async def test_queue_enforces_size_duplicate_and_interrupted_recovery(fake_db):
    await fake_db.ensure_user(6001)
    qm = queue_mod.JobQueueManager()

    # Job exceeding 1800 MB rejected
    big_job = await fake_db.create_job(
        {
            "job_id": "big1",
            "user_id": 6001,
            "chat_id": 6001,
            "group_id": None,
            "file_name": "huge.mkv",
            "file_size": 1900 * 1024 * 1024,
            "status": "configuring",
        }
    )
    ok_big, msg_big, _ = await qm.enqueue_job(big_job, source_key="6001:tg:1")
    assert ok_big is False
    assert "exceeds" in msg_big

    # Normal job accepted & duplicate blocked
    ok_job = await fake_db.create_job(
        {
            "job_id": "ok1",
            "user_id": 6001,
            "chat_id": 6001,
            "group_id": None,
            "file_name": "ok.mp4",
            "file_size": 50 * 1024 * 1024,
            "status": "configuring",
        }
    )
    ok1, _, pos1 = await qm.enqueue_job(ok_job, source_key="6001:tg:99")
    assert ok1 is True and pos1 == 1

    # Free user strict 1-task-at-a-time rejects a second concurrent non-batch job
    second_job = await fake_db.create_job(
        {
            "job_id": "ok_second",
            "user_id": 6001,
            "chat_id": 6001,
            "group_id": None,
            "file_name": "other.mp4",
            "file_size": 50 * 1024 * 1024,
            "status": "configuring",
        }
    )
    ok_sec, msg_sec, _ = await qm.enqueue_job(second_job, source_key="6001:tg:100")
    assert ok_sec is False
    assert "task(s) at a time" in msg_sec

    # Admin increases free_concurrent_limit to 2 dynamically -> second job now allowed
    await fake_db.update_admin_settings({"free_concurrent_limit": 2})
    ok_sec2, _, _ = await qm.enqueue_job(second_job, source_key="6001:tg:100")
    assert ok_sec2 is True

    dup_job = await fake_db.create_job(
        {
            "job_id": "ok2",
            "user_id": 6001,
            "chat_id": 6001,
            "group_id": None,
            "file_name": "clip.mp4",
            "file_size": 50 * 1024 * 1024,
            "status": "configuring",
        }
    )
    ok2, msg2, _ = await qm.enqueue_job(dup_job, source_key="6001:tg:99")
    assert ok2 is False
    assert "already queued" in msg2

    # Startup marks interrupted jobs (ok1 and ok_second)
    interrupted = await fake_db.mark_interrupted_jobs_on_startup()
    assert interrupted == 2
    assert (await fake_db.get_job("ok1"))["status"] == "interrupted"
    assert (await fake_db.get_job("ok_second"))["status"] == "interrupted"


@pytest.mark.asyncio
async def test_pm_access_and_inline_access_controls(fake_db):
    await fake_db.ensure_user(7001)
    await fake_db.upsert_admin(7002, "moderator", added_by=999)

    # Moderator does not have manage_access by default, Owner can grant it
    assert await perm_mod.has_admin_permission(7002, "manage_access") is False
    await fake_db.update_admin_permissions(7002, {"manage_access": True})
    assert await perm_mod.has_admin_permission(7002, "manage_access") is True

    # Close PM tasks
    await fake_db.update_admin_settings({"pm_mode_enabled": False, "inline_mode_enabled": False})

    replied = []
    async def fake_reply(text, **kw):
        replied.append(text)

    pm_msg = SimpleNamespace(
        chat=SimpleNamespace(id=7001, type=ChatType.PRIVATE),
        from_user=SimpleNamespace(id=7001),
        reply_text=fake_reply,
    )
    grp_msg = SimpleNamespace(
        chat=SimpleNamespace(id=-100999, type=ChatType.SUPERGROUP),
        from_user=SimpleNamespace(id=7001),
        reply_text=fake_reply,
    )
    admin_pm_msg = SimpleNamespace(
        chat=SimpleNamespace(id=7002, type=ChatType.PRIVATE),
        from_user=SimpleNamespace(id=7002),
        reply_text=fake_reply,
    )

    assert await perm_mod.check_pm_access(pm_msg) is False
    assert await perm_mod.check_pm_access(grp_msg) is True
    assert await perm_mod.check_pm_access(admin_pm_msg) is True


@pytest.mark.asyncio
async def test_admin_controls_all_normal_user_function_limits(fake_db):
    await fake_db.ensure_user(8001)
    lim_default = await limits_mod.get_effective_limits(8001)
    assert lim_default.allow_ddl is True
    assert lim_default.allow_batch is True
    assert lim_default.allow_af is True
    assert lim_default.allow_subtitles is True
    assert lim_default.allow_watermark is True
    assert lim_default.allow_metadata is True
    assert lim_default.can_use_advanced is False
    assert lim_default.allow_10bit is False
    assert lim_default.allow_custom_res is False
    assert lim_default.max_duration_sec == 0

    await fake_db.update_admin_settings(
        {
            "free_allow_ddl": False,
            "free_allow_batch": False,
            "free_allow_af": False,
            "free_allow_subtitles": False,
            "free_allow_watermark": False,
            "free_allow_metadata": False,
            "free_allow_advanced": True,
            "free_allow_10bit": True,
            "free_allow_custom_res": True,
            "free_max_duration_sec": 1800,
        }
    )
    lim_updated = await limits_mod.get_effective_limits(8001)
    assert lim_updated.allow_ddl is False
    assert lim_updated.allow_batch is False
    assert lim_updated.allow_af is False
    assert lim_updated.allow_subtitles is False
    assert lim_updated.allow_watermark is False
    assert lim_updated.allow_metadata is False
    assert lim_updated.can_use_advanced is True
    assert lim_updated.allow_10bit is True
    assert lim_updated.allow_custom_res is True
    assert "custom" in lim_updated.allowed_resolutions
    assert lim_updated.max_duration_sec == 1800
