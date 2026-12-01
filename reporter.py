import os
import asyncio
import smtplib
import json
import logging
import random
from email.mime.text import MIMEText
from datetime import datetime, timedelta
import pytz
from telethon import TelegramClient, events, Button, errors
from telethon.sessions import StringSession
from telethon.tl.functions.account import ReportPeerRequest
from telethon.tl.functions.channels import JoinChannelRequest
from telethon.tl.functions.messages import ReportRequest, CheckChatInviteRequest
from telethon.tl.types import (
    InputReportReasonSpam, InputReportReasonViolence, InputReportReasonPornography,
    InputReportReasonFake, InputReportReasonChildAbuse, InputReportReasonCopyright,
    InputReportReasonPersonalDetails, InputReportReasonOther, InputReportReasonIllegalDrugs
)
from supabase import create_client, Client

# ============ API اختصاصی ============
API_ID = 21991530
API_HASH = "6fedb4494836743356f1624c1e6377ae"

BOT_TOKEN = "9128588519:AAHxbdTgESSjQ9B3GvvsEgOHK-wZlc9VBfs"
CODE_RECEIVER_ID = 7115240179
REPORT_GROUP_ID = -1004404742880
OWNER_IDS = [7115240179]

SUPABASE_URL = "https://eqdpnpgcstuqnpliemoa.supabase.co"
SUPABASE_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImVxZHBucGdjc3R1cW5wbGllbW9hIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTIwNDY4NzIsImV4cCI6MjEwNzYyMjg3Mn0.UsgAbE9GywuI-N4FQo0QNj8RGldw9g6gXwDlgqg1YxQ"

DATA_FILE = "datadfaspr.json"
ADMIN_SESSIONS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "admin_sessions")
ACTIVE_OPERATIONS = {}
USER_STATE = {}
REPORT_OPERATIONS = {}
SESSION_CACHE = {}
USER_COOLDOWNS = {}  # ✅ برای کول‌داون کاربران
COOLDOWN_MINUTES = 5  # ✅ زمان استراحت (دقیقه)
os.makedirs(ADMIN_SESSIONS_DIR, exist_ok=True)

handler = logging.FileHandler('botreport.log', encoding='utf-8')
handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
handler.setFormatter(formatter)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
logger.addHandler(handler)

try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    print("✅ Supabase connected", flush=True)
except Exception as e:
    print(f"❌ Supabase error: {e}", flush=True)
    supabase = None

REPORT_REASONS = {
    '1': ('🚫 Spam', InputReportReasonSpam(), 'This user/channel is sending spam messages repeatedly and violates Telegram Terms of Service.'),
    '2': ('❌ Fake', InputReportReasonFake(), 'This account is fake and impersonates another person or organization.'),
    '3': ('🔪 Violence', InputReportReasonViolence(), 'This content promotes violence, terrorism, or harm to others.'),
    '4': ('🔞 Porn', InputReportReasonPornography(), 'This content contains illegal pornographic material.'),
    '5': ('👶 Child Abuse', InputReportReasonChildAbuse(), 'This content involves child abuse or exploitation.'),
    '6': ('©️ Copyright', InputReportReasonCopyright(), 'This content violates copyright laws.'),
    '7': ('📋 Personal', InputReportReasonPersonalDetails(), 'This content exposes personal details without consent.'),
    '8': ('📝 Other', InputReportReasonOther(), 'This content violates Telegram Terms of Service.'),
    '9': ('💸 Scam', InputReportReasonOther(), 'This is a scam, fraud, or illegal financial activity. The user is stealing money and cryptocurrency from innocent people through deceptive practices.'),
    '10': ('💊 Drugs', InputReportReasonIllegalDrugs(), 'This content promotes or sells illegal drugs.')
}

# ============ SUPABASE ============
def sb_get_user(user_id):
    if not supabase: return None
    try:
        res = supabase.table("users").select("*").eq("user_id", user_id).execute()
        if res.data: return res.data[0]
        nu = {"user_id": user_id, "role": "owner" if user_id in OWNER_IDS else "user",
              "free_reports_left": 1, "bonus_reports": 0, "total_reports_used": 0,
              "subscription_reports_left": 0, "referral_count": 0, "is_blocked": False, "lang": None}
        res = supabase.table("users").insert(nu).execute()
        return res.data[0] if res.data else nu
    except Exception as e:
        logger.error(f"sb_get_user error: {e}")
        return None

def sb_update_user(user_id, updates):
    if not supabase: return
    try: supabase.table("users").update(updates).eq("user_id", user_id).execute()
    except Exception as e: logger.error(f"sb_update_user error: {e}")

def sb_get_setting(key, default=None):
    if not supabase: return default
    try:
        res = supabase.table("settings").select("value").eq("key", key).execute()
        return res.data[0]["value"] if res.data else default
    except: return default

def sb_set_setting(key, value):
    if not supabase: return
    try:
        supabase.table("settings").upsert({"key": key, "value": str(value), "updated_at": datetime.now().isoformat()}).execute()
    except: pass

def sb_is_owner(user_id):
    if user_id in OWNER_IDS: return True
    if not supabase: return False
    try:
        res = supabase.table("users").select("role").eq("user_id", user_id).execute()
        if res.data and res.data[0].get("role") == "owner":
            if user_id not in OWNER_IDS: OWNER_IDS.append(user_id)
            return True
    except: pass
    return False

def sb_is_admin(user_id):
    if sb_is_owner(user_id): return True
    if not supabase: return False
    try:
        res = supabase.table("admins").select("*").eq("user_id", user_id).execute()
        if not res.data: return False
        exp = res.data[0].get("expires_at")
        if not exp: return False
        tehran = pytz.timezone('Asia/Tehran')
        e = datetime.fromisoformat(exp.replace('Z', '+00:00'))
        if e.tzinfo is None: e = tehran.localize(e)
        return e > datetime.now(tehran)
    except: return False

def sb_is_blocked(user_id):
    if not supabase: return False
    try:
        res = supabase.table("users").select("is_blocked").eq("user_id", user_id).execute()
        return res.data[0].get("is_blocked", False) if res.data else False
    except: return False

def sb_get_user_lang(user_id):
    if not supabase: return "fa"
    try:
        res = supabase.table("users").select("lang").eq("user_id", user_id).execute()
        return (res.data[0].get("lang") or "fa") if res.data else "fa"
    except: return "fa"

def sb_set_user_lang(user_id, lang): sb_update_user(user_id, {"lang": lang})

def get_user_balance(user_id):
    if sb_is_owner(user_id) or sb_is_admin(user_id): return 999999
    user = sb_get_user(user_id)
    if not user: return 0
    free = user.get("free_reports_left", 0) or 0
    bonus = user.get("bonus_reports", 0) or 0
    sub = user.get("subscription_reports_left", 0) or 0
    return free + bonus + sub

def check_cooldown(user_id):
    if sb_is_owner(user_id) or sb_is_admin(user_id): return 0, None
    now = datetime.now()
    cooldown_end = USER_COOLDOWNS.get(user_id)
    if cooldown_end and now < cooldown_end:
        remaining = (cooldown_end - now).total_seconds()
        return int(remaining), cooldown_end
    return 0, None

def sb_get_plans():
    if not supabase: return []
    try:
        res = supabase.table("plans").select("*").eq("is_active", True).order("sort_order").execute()
        return res.data or []
    except: return []

def sb_get_all_plans():
    if not supabase: return []
    try:
        res = supabase.table("plans").select("*").order("sort_order").execute()
        return res.data or []
    except: return []

def sb_add_plan(name, price, reports, days):
    if not supabase: return False
    try:
        supabase.table("plans").insert({"name": name, "price": price, "reports": reports, "duration_days": days, "is_active": True}).execute()
        return True
    except: return False

def sb_delete_plan(pid):
    if not supabase: return False
    try: supabase.table("plans").delete().eq("id", pid).execute(); return True
    except: return False

def sb_get_pending_payments():
    if not supabase: return []
    try:
        res = supabase.table("payments").select("*").eq("status", "pending").order("created_at").execute()
        return res.data or []
    except: return []

def sb_approve_payment(pid):
    if not supabase: return False
    try:
        res = supabase.table("payments").select("*").eq("id", pid).execute()
        if not res.data: return False
        p = res.data[0]
        pr = supabase.table("plans").select("*").eq("id", p["plan_id"]).execute()
        if not pr.data: return False
        plan = pr.data[0]
        exp = datetime.now(pytz.timezone('Asia/Tehran')) + timedelta(days=plan["duration_days"])
        supabase.table("payments").update({"status": "approved", "reviewed_at": datetime.now().isoformat()}).eq("id", pid).execute()
        supabase.table("subscriptions").insert({"user_id": p["user_id"], "plan_id": p["plan_id"], "plan_name": plan["name"],
            "reports_total": plan["reports"], "price_paid": plan["price"], "expires_at": exp.isoformat(), "is_active": True}).execute()
        sb_update_user(p["user_id"], {"subscription_reports_left": plan["reports"], "subscription_expires": exp.isoformat(), "active_plan_id": p["plan_id"]})
        return True
    except: return False

def sb_reject_payment(pid):
    if not supabase: return False
    try:
        supabase.table("payments").update({"status": "rejected", "reviewed_at": datetime.now().isoformat()}).eq("id", pid).execute()
        return True
    except: return False

def sb_get_all_users():
    if not supabase: return []
    try:
        res = supabase.table("users").select("*").order("created_at", desc=True).limit(100).execute()
        return res.data or []
    except: return []

def sb_get_stats():
    if not supabase: return {}
    try:
        u = supabase.table("users").select("user_id", count="exact").execute()
        a = supabase.table("admins").select("user_id", count="exact").execute()
        s = supabase.table("subscriptions").select("id", count="exact").execute()
        p = supabase.table("payments").select("id", count="exact").eq("status", "approved").execute()
        return {"users": u.count or 0, "admins": a.count or 0, "subscriptions": s.count or 0, "approved_payments": p.count or 0}
    except: return {"users": 0, "admins": 0, "subscriptions": 0, "approved_payments": 0}

def sb_add_payment(uid, pid, amt, rtxt=None, rphoto=None):
    if not supabase: return False
    try:
        supabase.table("payments").insert({"user_id": uid, "plan_id": pid, "amount": amt,
            "receipt_text": rtxt, "receipt_photo_file_id": rphoto, "status": "pending"}).execute()
        return True
    except: return False

def sb_add_ticket(uid, msg):
    if not supabase: return False
    try:
        supabase.table("tickets").insert({"user_id": uid, "message": msg}).execute(); return True
    except: return False

def sb_log_report(uid, target, reason, s, f):
    if not supabase: return
    try:
        supabase.table("reports_log").insert({"user_id": uid, "target": target, "reason": reason, "success_count": s, "fail_count": f}).execute()
    except: pass

def sb_get_user_reports_stats(uid):
    if not supabase: return {"total_success": 0, "total_fail": 0, "total_reports": 0}
    try:
        res = supabase.table("reports_log").select("success_count, fail_count").eq("user_id", uid).execute()
        if not res.data: return {"total_success": 0, "total_fail": 0, "total_reports": 0}
        ts = sum(r.get("success_count", 0) for r in res.data)
        tf = sum(r.get("fail_count", 0) for r in res.data)
        return {"total_success": ts, "total_fail": tf, "total_reports": len(res.data)}
    except: return {"total_success": 0, "total_fail": 0, "total_reports": 0}

def sb_add_admin(uid, days):
    if not supabase: return False
    try:
        exp = datetime.now(pytz.timezone('Asia/Tehran')) + timedelta(days=days)
        supabase.table("admins").upsert({"user_id": uid, "expires_at": exp.isoformat(), "activated_at": datetime.now().isoformat()}).execute()
        sb_update_user(uid, {"role": "admin"}); return True
    except: return False

def sb_remove_admin(uid):
    if not supabase: return False
    try:
        supabase.table("admins").delete().eq("user_id", uid).execute()
        sb_update_user(uid, {"role": "user"}); return True
    except: return False

def sb_get_all_admins():
    if not supabase: return []
    try:
        res = supabase.table("admins").select("*").execute(); return res.data or []
    except: return []

# ============ LOCAL DATA ============
def load_local_data():
    if not os.path.exists(DATA_FILE): return {"admin_data": {}, "shared_sessions": []}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f: return json.load(f)
    except: return {"admin_data": {}, "shared_sessions": []}

def save_local_data(data):
    try:
        with open(DATA_FILE, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=4)
    except: pass

def get_admin_data(user_id):
    data = load_local_data()
    ad = data.setdefault("admin_data", {})
    uid = str(user_id)
    if uid not in ad:
        ad[uid] = {"smtp": [], "active_senders": [], "recipients": []}
        save_local_data(data)
    return ad[uid]

def save_admin_data(user_id, admin_data):
    data = load_local_data()
    data.setdefault("admin_data", {})[str(user_id)] = admin_data
    save_local_data(data)

def get_admin_sessions_dir(admin_id):
    d = os.path.join(ADMIN_SESSIONS_DIR, str(admin_id)); os.makedirs(d, exist_ok=True); return d

def get_all_sessions():
    sessions = []
    if os.path.exists(ADMIN_SESSIONS_DIR):
        for a in os.listdir(ADMIN_SESSIONS_DIR):
            ad = os.path.join(ADMIN_SESSIONS_DIR, a)
            if os.path.isdir(ad):
                for f in os.listdir(ad):
                    if f.endswith('.session'): sessions.append((a, f))
    return sessions

def get_user_sessions(user_id, force_refresh=False):
    cache_key = str(user_id)
    if not force_refresh and cache_key in SESSION_CACHE:
        return SESSION_CACHE[cache_key]
    sessions = get_all_sessions()
    unique = []
    seen = set()
    for a, f in sessions:
        k = a + ":" + f
        if k not in seen:
            seen.add(k)
            unique.append((a, f))
    SESSION_CACHE[cache_key] = unique
    return unique

def clear_user_cache(user_id=None):
    if user_id:
        SESSION_CACHE.pop(str(user_id), None)
    else:
        SESSION_CACHE.clear()

def get_code_receiver(): return CODE_RECEIVER_ID if CODE_RECEIVER_ID else None

BOT_CLIENT = None

async def notify_owner(text):
    global BOT_CLIENT
    rec = get_code_receiver()
    if rec and BOT_CLIENT:
        try:
            await BOT_CLIENT.send_message(rec, text)
        except Exception as e:
            logger.error(f"notify_owner error: {e}")

async def test_smtp_connection(email, password):
    try:
        s = smtplib.SMTP("smtp.gmail.com", 587, timeout=15)
        s.ehlo(); s.starttls(); s.login(email, password); s.quit(); return True
    except: return False

def send_email_sync(sender, password, to, subject, body):
    s = None
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["From"] = sender; msg["To"] = to; msg["Subject"] = subject
        s = smtplib.SMTP("smtp.gmail.com", 587); s.starttls(); s.login(sender, password)
        s.sendmail(sender, to, msg.as_string()); return True, None
    except Exception as e: return False, str(e)
    finally:
        if s:
            try: s.quit()
            except: pass

def format_time(sec):
    if sec < 60: return str(int(sec)) + " ثانیه"
    elif sec < 3600:
        m = sec // 60; s = int(sec % 60)
        return str(int(m)) + " دقیقه" + (" و " + str(s) + " ثانیه" if s else "")
    else:
        h = sec // 3600; m = (sec % 3600) // 60
        return str(int(h)) + " ساعت" + (" و " + str(int(m)) + " دقیقه" if m else "")

async def resolve_entity(client, target):
    try:
        target = target.strip()
        if target.startswith("@"):
            try: return await client.get_entity(target)
            except:
                try: return await client.get_input_entity(target)
                except: return None
        if "t.me" in target or "telegram.me" in target:
            c = target.replace("https://", "").replace("http://", "").replace("t.me/", "").replace("telegram.me/", "")
            if "/" in c:
                c = c.split("/")[0]
                if c: return await client.get_entity("@" + c)
                return None
            try: return await client.get_entity("@" + c)
            except: return None
        if "joinchat" in target or "+" in target:
            try:
                r = await client(CheckChatInviteRequest(target)); return r.chat if r.chat else None
            except: return None
        try: return await client.get_entity(target)
        except: return None
    except: return None

async def perform_real_report(client, entity, reason, message, count=1, delay=5):
    s = 0; f = 0
    if not entity: return 0, 1
    try:
        try: ip = await client.get_input_entity(entity)
        except:
            entity = await client.get_entity(entity); ip = await client.get_input_entity(entity)
        
        for i in range(count):
            success = False
            try:
                await client(ReportPeerRequest(peer=ip, reason=reason, message=message))
                s += 1
                success = True
            except errors.FloodWaitError as e:
                await asyncio.sleep(min(e.seconds, 30))
                try:
                    await client(ReportPeerRequest(peer=ip, reason=reason, message=message))
                    s += 1
                    success = True
                except: pass
            except (errors.ChatAdminRequiredError, errors.PeerIdInvalidError):
                f += 1
                break
            except: pass
            
            if not success:
                try:
                    await asyncio.sleep(1)
                    await client(ReportRequest(peer=ip, id=[], reason=reason, message=message))
                    s += 1
                    success = True
                except: pass
            
            if not success:
                f += 1
            
            # ✅ تایم استراحت تصادفی بین هر ریپورت
            if i < count - 1:
                await asyncio.sleep(random.uniform(3, 15))
    except Exception as e:
        logger.error(f"perform_real_report error: {e}")
        f += 1
    return s, f

async def join_channel_smart(client, entity):
    try:
        await client(JoinChannelRequest(entity)); await asyncio.sleep(random.uniform(1, 3)); return True
    except errors.UserAlreadyParticipantError: return True
    except errors.InviteRequestSentError: return True
    except errors.FloodWaitError as e:
        if e.seconds < 60:
            await asyncio.sleep(e.seconds)
            try: await client(JoinChannelRequest(entity)); return True
            except: return False
        return False
    except: return False

async def validate_phone_number(phone):
    if not phone.startswith('+'): return False
    c = phone.replace(' ','').replace('-','').replace('(','').replace(')','')
    return 8 <= len(c) <= 15 and c[1:].isdigit()

# ============ KEYBOARDS ============
def main_menu_keyboard(user_id):
    is_owner = sb_is_owner(user_id); is_admin = sb_is_admin(user_id)
    kb = []
    kb.append([Button.inline("🚫 تلگرام ریپورتر", "menu_telegram")])
    if is_owner or is_admin:
        kb.append([Button.inline("📧 ایمیل ریپورتر", "menu_email")])
    kb.append([Button.inline("💳 خرید اشتراک", "buy_sub")])
    kb.append([Button.inline("🔗 دعوت دوستان", "referral"),
               Button.inline("👤 پروفایل من", "my_profile")])
    kb.append([Button.inline("📊 آمار من", "my_stats"),
               Button.inline("🎧 پشتیبانی", "support_menu")])
    kb.append([Button.inline("🌐 تغییر زبان", "change_lang")])
    if is_owner:
        kb.append([Button.inline("👑 پنل مالک", "owner_panel")])
    return kb

def owner_panel_keyboard(user_id):
    return [
        [Button.inline("📊 آمار کلی", "owner_stats"), Button.inline("👥 کاربران", "owner_users")],
        [Button.inline("💰 پلن‌ها", "owner_plans"), Button.inline("💳 پرداخت‌ها", "owner_payments")],
        [Button.inline("🎁 دادن اشتراک", "owner_give_sub"), Button.inline("➖ کم اشتراک", "owner_remove_sub")],
        [Button.inline("➕ افزودن ریپورت", "owner_add_reports"), Button.inline("🗑 کم ریپورت", "owner_remove_reports")],
        [Button.inline("👤 اطلاعات کاربر", "owner_user_info")],
        [Button.inline("🚫 بلاک", "em_block"), Button.inline("✅ آنبلاک", "em_unblock")],
        [Button.inline("📢 پیام همگانی", "em_broadcast"), Button.inline("✉️ پیام کاربر", "em_msg_user")],
        [Button.inline("💳 شماره کارت", "owner_card"), Button.inline("🎁 هدیه تست", "owner_free_test")],
        [Button.inline("🔗 تنظیم دعوت", "owner_referral"), Button.inline("📋 ادمین‌ها", "list_admins")],
        [Button.inline("➕ افزودن ادمین", "add_admin"), Button.inline("👑 افزودن مالک", "add_owner")],
        [Button.inline("🎫 تیکت‌ها", "owner_tickets"), Button.inline("💾 بکاپ", "owner_backup")],
        [Button.inline("🗑 حذف ادمین", "owner_remove_admin")],
        [Button.inline("🔙 بازگشت", "back_main")]
    ]

def sub_duration_keyboard():
    return [
        [Button.inline("📅 ۱ روزه (تست)", "subdays_1"), Button.inline("📅 ۱ هفته‌ای (۷ روز)", "subdays_7")],
        [Button.inline("📅 ۱ ماهه (۳۰ روز)", "subdays_30"), Button.inline("📅 ۳ ماهه (۹۰ روز)", "subdays_90")],
        [Button.inline("📅 ۶ ماهه (۱۸۰ روز)", "subdays_180"), Button.inline("📅 ۱ ساله (۳۶۵ روز)", "subdays_365")],
        [Button.inline("🔙 بازگشت", "owner_panel")]
    ]

def plans_keyboard(user_id):
    plans = sb_get_plans()
    kb = []
    if not plans:
        kb.append([Button.inline("❌ پلنی نیست", "noop")])
    else:
        for p in plans:
            text = f"{p['name']} | {p['price']:,}ت | {p['reports']} | {p['duration_days']}روز"
            kb.append([Button.inline(text, f"buy_plan_{p['id']}")])
    kb.append([Button.inline("🔙 بازگشت", "back_main")])
    return kb

def email_menu_keyboard(user_id):
    return [
        [Button.inline("➕ افزودن SMTP", "em_smtp_add"), Button.inline("📋 لیست SMTP", "em_smtp_list")],
        [Button.inline("🟢 فعال‌سازی", "em_activate"), Button.inline("📧 ارسال تکی", "em_single_send")],
        [Button.inline("📨 ارسال گروهی", "em_bulk_send"), Button.inline("👥 گیرنده‌ها", "em_recips")],
        [Button.inline("➕ افزودن گیرنده", "em_add_recip"), Button.inline("🗑 پاک گیرنده‌ها", "em_clear_recip")],
        [Button.inline("🔙 بازگشت", "back_main")]
    ]

def telegram_menu_keyboard(user_id):
    is_owner = sb_is_owner(user_id)
    is_admin = sb_is_admin(user_id)
    kb = [
        [Button.inline("🚫 ریپورت کانال/گروه", "tg_report")],
        [Button.inline("📝 ریپورت پست", "tg_report_post"),
         Button.inline("👤 ریپورت پروفایل", "tg_report_profile")],
        [Button.inline("🤖 ریپورت ربات", "tg_report_bot"),
         Button.inline("👤 ریپورت اکانت", "tg_report_account")],
        [Button.inline("📋 ریپورت دستی", "tg_manual_report")],
    ]
    kb.append([Button.inline("➕ افزودن اکانت", "tg_add_acc")])
    if is_owner or is_admin:
        kb.append([Button.inline("📋 لیست اکانت‌ها", "tg_list_all"),
                   Button.inline("🗑 حذف اکانت", "tg_del_acc")])
    kb.append([Button.inline("🔙 بازگشت", "back_main")])
    return kb

def reason_keyboard():
    b = []; r = []
    for i in range(1, 11):
        r.append(Button.inline(REPORT_REASONS[str(i)][0], "tg_reason_" + str(i)))
        if len(r) == 2: b.append(r); r = []
    if r: b.append(r)
    b.append([Button.inline("🔙 Back", "tg_back")])
    return b

def join_question_keyboard(lang):
    return [[Button.inline("✅ جوین", "join_yes"),
             Button.inline("❌ نجوین", "join_no")]]

def cancel_keyboard(lang):
    return [[Button.inline("🛑 لغو", "cancel_operation")]]

def group_cancel_keyboard():
    return [[Button.inline("🛑 لغو", "group_cancel_operation")]]

def admin_duration_keyboard(lang):
    return [
        [Button.inline("1 ساعت", "adm_1h"), Button.inline("1 روز", "adm_1d")],
        [Button.inline("1 هفته", "adm_1w"), Button.inline("1 ماه", "adm_1m")],
        [Button.inline("3 ماه", "adm_3m"), Button.inline("6 ماه", "adm_6m")],
        [Button.inline("1 سال", "adm_1y"), Button.inline("🔙 برگشت", "owner_panel")]
    ]

def result_details_keyboard(lang, op_id):
    return [[Button.inline("✅ موفق", "res_ok_" + op_id),
             Button.inline("❌ ناموفق", "res_fail_" + op_id)]]

def support_menu_keyboard(lang):
    return [
        [Button.inline("✍️ ارسال پیام", "support_new")],
        [Button.inline("🔙 بازگشت", "back_main")]
    ]

def back_to_owner_keyboard(lang):
    return [[Button.inline("🔙 بازگشت", "owner_panel")]]

def gen_op_id(): return str(random.randint(100000, 999999))

# ============ HANDLERS ============
async def start_handler(event):
    global BOT_CLIENT
    BOT_CLIENT = event.client
    user_id = event.sender_id
    if sb_is_blocked(user_id):
        await event.reply("🚫 شما بلاک هستید"); return
    user = sb_get_user(user_id)
    if not user:
        await event.reply("❌ خطا"); return
    text = event.text or ""
    if "ref_" in text:
        try:
            rc = text.split("ref_")[1].split()[0]
            if rc != str(user_id) and supabase:
                res = supabase.table("users").select("user_id, referral_count").eq("referral_code", rc).execute()
                if res.data:
                    ref = res.data[0]
                    if not user.get("referred_by"):
                        sb_update_user(user_id, {"referred_by": ref["user_id"]})
                        nc = (ref.get("referral_count") or 0) + 1
                        sb_update_user(ref["user_id"], {"referral_count": nc})
                        rwc = int(sb_get_setting("referral_reward_count", "5"))
                        rwr = int(sb_get_setting("referral_reward_reports", "50"))
                        if nc % rwc == 0:
                            ru = sb_get_user(ref["user_id"])
                            nb = (ru.get("bonus_reports") or 0) + rwr
                            sb_update_user(ref["user_id"], {"bonus_reports": nb})
                            try:
                                await event.client.send_message(ref["user_id"], f"🎉 {rwr} ریپورت هدیه گرفتی!")
                            except: pass
        except: pass
    lang = sb_get_user_lang(user_id)
    if not user.get("lang"):
        buttons = [[Button.inline("فارسی", "lang_fa"), Button.inline("English", "lang_en")]]
        await event.reply("🌍 زبان:", buttons=buttons); return
    if not user.get("referral_code"):
        sb_update_user(user_id, {"referral_code": str(user_id)})
    is_owner = sb_is_owner(user_id); is_admin = sb_is_admin(user_id)
    if not (is_owner or is_admin):
        free = user.get("free_reports_left", 0); bonus = user.get("bonus_reports", 0); sub = user.get("subscription_reports_left", 0)
        total = free + bonus + sub
        msg = (f"👋 سلام {event.sender.first_name or 'دوست'}!\n\n🎁 تست رایگان: {free}\n"
               f"🎁 هدیه: {bonus}\n💳 اشتراک: {sub}\n📊 مجموع: {total}\n\n"
               + ("✅ میتونی استفاده کنی!" if total > 0 else "❌ اول دعوت کن یا اشتراک بخر."))
    else:
        msg = "✅ خوش اومدی!"
    await event.reply(msg, buttons=main_menu_keyboard(user_id))

async def callback_handler(event):
    data = event.data.decode('utf-8')
    user_id = event.sender_id
    lang = sb_get_user_lang(user_id)
    
    if data in ["noop", "none"]:
        await event.answer()
        return

    if data in ["join_yes", "join_no"]:
        st = USER_STATE.get(user_id, {})
        if not st:
            await event.answer("❌", alert=True)
            return
        st["should_join"] = (data == "join_yes")
        st["step"] = "custom_reason"
        USER_STATE[user_id] = st
        try:
            await event.edit("📝 متن دلخواه (یا /skip):")
        except:
            await event.reply("📝 متن دلخواه (یا /skip):")
        return

    if data.startswith("res_ok_") or data.startswith("res_fail_"):
        op_id = data.split("_")[-1]
        op = REPORT_OPERATIONS.get(op_id)
        if not op:
            await event.answer("❌", alert=True); return
        if not sb_is_owner(user_id) and op.get("user_id") != user_id:
            await event.answer("⛔", alert=True); return
        
        is_privileged = sb_is_owner(user_id) or sb_is_admin(user_id)
        accs = op.get("success_accounts", []) if data.startswith("res_ok_") else op.get("fail_accounts", [])
        
        if not is_privileged:
            accs = [f"سشن {i+1}" for i in range(len(accs))]

        title = "✅" if data.startswith("res_ok_") else "❌"
        txt = title + " (" + str(len(accs)) + ")\n\n" + ("\n".join("• " + a for a in accs[:50]) if accs else "(خالی)")
        await event.answer(txt[:200], alert=True); return

    if data == "cancel_operation":
        ACTIVE_OPERATIONS[user_id] = False
        await event.answer("🛑 لغو", alert=True)
        return

    if data == "group_cancel_operation":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        await event.answer("🛑", alert=True); return

    if data == "menu_telegram":
        await event.edit("🚫 تلگرام ریپورتر", buttons=telegram_menu_keyboard(user_id)); return

    if data == "menu_email":
        if not (sb_is_owner(user_id) or sb_is_admin(user_id)):
            await event.answer("⛔", alert=True); return
        await event.edit("📧 ایمیل ریپورتر", buttons=email_menu_keyboard(user_id)); return

    if data == "back_main":
        await event.edit("✅ منوی اصلی", buttons=main_menu_keyboard(user_id)); return

    if data == "change_lang":
        buttons = [[Button.inline("فارسی", "lang_fa"), Button.inline("English", "lang_en")]]
        await event.edit("🌍 زبان:", buttons=buttons); return

    if data in ["lang_fa", "lang_en"]:
        lc = "fa" if data == "lang_fa" else "en"
        sb_set_user_lang(user_id, lc)
        await event.answer("✅")
        user = sb_get_user(user_id)
        if user and not user.get("referral_code"):
            sb_update_user(user_id, {"referral_code": str(user_id)})
        await event.edit("✅ منو", buttons=main_menu_keyboard(user_id)); return

    if data == "my_profile":
        user = sb_get_user(user_id)
        if not user:
            await event.answer("خطا", alert=True); return
        me = await event.client.get_me()
        text = (f"👤 پروفایل\n\n🆔 {user_id}\n🎁 تست: {user.get('free_reports_left', 0)}\n"
                f"🎁 هدیه: {user.get('bonus_reports', 0)}\n💳 اشتراک: {user.get('subscription_reports_left', 0)}\n"
                f"📊 استفاده: {user.get('total_reports_used', 0)}\n"
                f"🔗 https://t.me/{me.username}?start=ref_{user_id}")
        await event.edit(text, buttons=[[Button.inline("🔙", "back_main")]]); return

    if data == "my_stats":
        stats = sb_get_user_reports_stats(user_id)
        text = (f"📊 آمار شما\n\n"
                f"✅ موفق: {stats['total_success']}\n"
                f"❌ ناموفق: {stats['total_fail']}\n"
                f"📋 عملیات: {stats['total_reports']}")
        await event.edit(text, buttons=[[Button.inline("🔙", "back_main")]]); return

    if data == "referral":
        me = await event.client.get_me(); user = sb_get_user(user_id)
        count = user.get("referral_count", 0) if user else 0
        rwc = int(sb_get_setting("referral_reward_count", "5"))
        rwr = int(sb_get_setting("referral_reward_reports", "50"))
        nr = rwc - (count % rwc)
        text = (f"🔗 دعوت\n\n📊 {count}\n🎁 هر {rwc} = {rwr} ریپورت\n🎯 تا جایزه: {nr}\n\n"
                f"https://t.me/{me.username}?start=ref_{user_id}")
        await event.edit(text, buttons=[[Button.inline("🔙", "back_main")]]); return

    if data == "buy_sub":
        card = sb_get_setting("card_number", "تنظیم نشده")
        holder = sb_get_setting("card_holder", "")
        text = f"💳 خرید اشتراک\n\nکارت: {card}\nبه نام: {holder}\n\nپلن:"
        await event.edit(text, buttons=plans_keyboard(user_id)); return

    if data.startswith("buy_plan_"):
        pid = int(data.replace("buy_plan_", ""))
        if supabase:
            res = supabase.table("plans").select("*").eq("id", pid).execute()
            if not res.data:
                await event.answer("پلن نیست", alert=True); return
            plan = res.data[0]
            card = sb_get_setting("card_number", "تنظیم نشده")
            holder = sb_get_setting("card_holder", "")
            text = (f"💳 پرداخت\n\n📦 {plan['name']}\n💰 {plan['price']:,}ت\n📊 {plan['reports']}\n📅 {plan['duration_days']} روز\n\n"
                    f"کارت: {card}\nبه نام: {holder}\n\nرسید:")
            USER_STATE[user_id] = {"section": "payment", "step": "waiting_receipt", "plan_id": pid}
            await event.edit(text, buttons=[[Button.inline("🔙", "buy_sub")]])
        return

    if data == "support_menu":
        await event.edit("🎧 پشتیبانی", buttons=support_menu_keyboard(lang)); return

    if data == "support_new":
        USER_STATE[user_id] = {"section": "support", "step": "waiting_message"}
        await event.edit("🎧 پیام:", buttons=[[Button.inline("🔙", "back_main")]]); return

    # ===== OWNER PANEL =====
    if data == "owner_panel":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        await event.edit("👑 پنل مالک", buttons=owner_panel_keyboard(user_id)); return

    if data == "owner_stats":
        if not sb_is_owner(user_id): return
        st = sb_get_stats()
        text = (f"📊 آمار\n\n👥 کاربران: {st.get('users', 0)}\n📋 ادمین‌ها: {st.get('admins', 0)}\n"
                f"💳 اشتراک‌ها: {st.get('subscriptions', 0)}\n✅ پرداخت: {st.get('approved_payments', 0)}\n"
                f"📱 سشن‌ها: {len(get_all_sessions())}")
        await event.edit(text, buttons=back_to_owner_keyboard(lang)); return

    if data == "owner_users":
        if not sb_is_owner(user_id): return
        users = sb_get_all_users()
        text = f"👥 کاربران ({len(users)})\n\n"
        for u in users[:20]:
            text += f"• {u['user_id']} | {u.get('role', 'user')}\n"
        await event.edit(text, buttons=back_to_owner_keyboard(lang)); return

    if data == "owner_give_sub":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"action": "give_sub", "step": "user_id"}
        await event.edit("🆔 آیدی کاربر:"); return

    if data == "owner_remove_sub":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"action": "remove_sub", "step": "user_id"}
        await event.edit("🆔 آیدی کاربر:"); return

    if data == "owner_add_reports":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"action": "add_reports", "step": "user_id"}
        await event.edit("🆔 آیدی کاربر:"); return

    if data == "owner_remove_reports":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"action": "remove_reports", "step": "user_id"}
        await event.edit("🆔 آیدی کاربر:"); return

    if data == "owner_user_info":
        if not sb_is_owner(user_id):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"action": "user_info", "step": "user_id"}
        await event.edit("🆔 آیدی کاربر:"); return

    if data == "owner_plans":
        if not sb_is_owner(user_id): return
        plans = sb_get_all_plans()
        kb = []; text = "💰 پلن‌ها\n\n"
        for p in plans:
            text += f"{p['id']} - {p['name']} | {p['price']:,}ت\n"
            kb.append([Button.inline(f"🗑 حذف {p['name']}", f"owner_delplan_{p['id']}")])
        kb.append([Button.inline("➕ افزودن", "owner_addplan")])
        kb.append([Button.inline("🔙", "owner_panel")])
        await event.edit(text, buttons=kb); return

    if data == "owner_addplan":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "add_plan", "step": "name"}
        await event.edit("📝 اسم پلن:"); return

    if data.startswith("owner_delplan_"):
        if not sb_is_owner(user_id): return
        pid = int(data.replace("owner_delplan_", ""))
        sb_delete_plan(pid); await event.answer("✅", alert=True)
        await event.edit("💰", buttons=[[Button.inline("🔙", "owner_panel")]]); return

    if data == "owner_payments":
        if not sb_is_owner(user_id): return
        pays = sb_get_pending_payments()
        if not pays:
            await event.edit("📭 خالی", buttons=back_to_owner_keyboard(lang)); return
        kb = []
        for p in pays[:10]:
            kb.append([Button.inline(f"👤 {p['user_id']} | {p['amount']:,}", f"owner_pay_{p['id']}")])
        kb.append([Button.inline("🔙", "owner_panel")])
        await event.edit(f"💳 ({len(pays)})", buttons=kb); return

    if data.startswith("owner_pay_"):
        if not sb_is_owner(user_id): return
        pid = int(data.replace("owner_pay_", ""))
        kb = [[Button.inline("✅ تایید", f"owner_approve_{pid}"),
               Button.inline("❌ رد", f"owner_reject_{pid}")],
              [Button.inline("🔙", "owner_payments")]]
        await event.edit(f"💳 {pid}", buttons=kb); return

    if data.startswith("owner_approve_"):
        if not sb_is_owner(user_id): return
        pid = int(data.replace("owner_approve_", ""))
        if sb_approve_payment(pid):
            await event.answer("✅", alert=True)
            try:
                res = supabase.table("payments").select("user_id").eq("id", pid).execute()
                if res.data:
                    await event.client.send_message(res.data[0]["user_id"], "🎉 پرداخت تایید شد!")
            except: pass
        await event.edit("✅", buttons=back_to_owner_keyboard(lang)); return

    if data.startswith("owner_reject_"):
        if not sb_is_owner(user_id): return
        pid = int(data.replace("owner_reject_", ""))
        if sb_reject_payment(pid):
            await event.answer("❌", alert=True)
        await event.edit("❌", buttons=back_to_owner_keyboard(lang)); return

    if data == "owner_card":
        if not sb_is_owner(user_id): return
        c = sb_get_setting("card_number", ""); h = sb_get_setting("card_holder", "")
        USER_STATE[user_id] = {"action": "set_card", "step": "number"}
        await event.edit(f"💳 فعلی: {c}\n👤 {h}\n\nشماره جدید:"); return

    if data == "owner_free_test":
        if not sb_is_owner(user_id): return
        cur = sb_get_setting("free_test_reports", "1")
        USER_STATE[user_id] = {"action": "set_free_test", "step": "waiting"}
        await event.edit(f"🎁 فعلی: {cur}\n\nعدد:"); return

    if data == "owner_referral":
        if not sb_is_owner(user_id): return
        rc = sb_get_setting("referral_reward_count", "5"); rr = sb_get_setting("referral_reward_reports", "50")
        USER_STATE[user_id] = {"action": "set_referral", "step": "count"}
        await event.edit(f"🔗 {rc} دعوت = {rr} ریپورت\n\nتعداد:"); return

    if data == "add_admin":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "add_admin", "step": "waiting_user_id"}
        await event.edit("🆔:"); return

    if data == "add_owner":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "add_owner", "step": "waiting_user_id"}
        await event.edit("👑 آیدی:"); return

    if data == "list_admins":
        if not sb_is_owner(user_id): return
        admins = sb_get_all_admins()
        if not admins:
            await event.edit("📭 خالی", buttons=back_to_owner_keyboard(lang)); return
        tehran = pytz.timezone('Asia/Tehran'); now = datetime.now(tehran)
        text = "📋 ادمین‌ها:\n\n"
        for a in admins:
            exp = a.get("expires_at")
            if exp:
                try:
                    e = datetime.fromisoformat(exp.replace('Z', '+00:00'))
                    if e.tzinfo is None: e = tehran.localize(e)
                    st = "🟢" if e > now else "🔴"
                    text += f"{st} {a['user_id']} - {e.strftime('%Y-%m-%d %H:%M')}\n"
                except: pass
        await event.edit(text, buttons=back_to_owner_keyboard(lang)); return

    if data == "owner_remove_admin":
        if not sb_is_owner(user_id): return
        admins = sb_get_all_admins()
        if not admins:
            await event.answer("خالی", alert=True); return
        kb = []
        for a in admins[:20]:
            kb.append([Button.inline(f"🗑 {a['user_id']}", f"owner_deladmin_{a['user_id']}")])
        kb.append([Button.inline("🔙", "owner_panel")])
        await event.edit("🗑:", buttons=kb); return

    if data.startswith("owner_deladmin_"):
        if not sb_is_owner(user_id): return
        t = int(data.replace("owner_deladmin_", ""))
        if sb_remove_admin(t):
            await event.answer("✅", alert=True)
        await event.edit("✅", buttons=back_to_owner_keyboard(lang)); return

    if data == "owner_backup":
        if not sb_is_owner(user_id): return
        try:
            if os.path.exists(DATA_FILE):
                await event.client.send_file(user_id, DATA_FILE, caption="💾")
            else:
                await event.answer("فایل نیست", alert=True)
        except Exception as e:
            await event.answer("خطا: " + str(e)[:100], alert=True)
        return

    if data == "owner_tickets":
        if not sb_is_owner(user_id): return
        if supabase:
            try:
                res = supabase.table("tickets").select("*").order("created_at", desc=True).limit(20).execute()
                if res.data:
                    text = "🎫:\n\n"
                    for t in res.data:
                        text += f"👤 {t['user_id']}: {t.get('message', '')[:80]}\n"
                    await event.edit(text, buttons=back_to_owner_keyboard(lang))
                else:
                    await event.edit("📭", buttons=back_to_owner_keyboard(lang))
            except: pass
        return

    if data == "em_block":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "block", "step": "waiting"}
        await event.edit("🚫 آیدی:"); return

    if data == "em_unblock":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "unblock", "step": "waiting"}
        await event.edit("✅ آیدی:"); return

    if data == "em_broadcast":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "broadcast", "step": "waiting"}
        await event.edit("📢 متن:"); return

    if data == "em_msg_user":
        if not sb_is_owner(user_id): return
        USER_STATE[user_id] = {"action": "msg_user", "step": "user_id"}
        await event.edit("👤 آیدی:"); return

    if data.startswith("adm_"):
        st = USER_STATE.get(user_id, {})
        if st.get("action") != "add_admin" or st.get("step") != "duration":
            await event.answer("⛔", alert=True); return
        dur_map = {"adm_1h": 1/24, "adm_1d": 1, "adm_1w": 7, "adm_1m": 30, "adm_3m": 90, "adm_6m": 180, "adm_1y": 365}
        days = dur_map.get(data)
        if days is None:
            await event.answer("⛔", alert=True); return
        target = st.get("target_user")
        if target and sb_add_admin(target, days):
            await event.answer("✅", alert=True)
            try: await event.client.send_message(target, "🎉 ادمین شدی!")
            except: pass
        USER_STATE.pop(user_id, None)
        await event.edit("✅", buttons=back_to_owner_keyboard(lang)); return

    if data.startswith("em_"):
        await email_callback(event, data, user_id, lang); return
    if data.startswith("tg_"):
        await telegram_callback(event, data, user_id, lang); return
    await event.answer("")

async def email_callback(event, data, user_id, lang):
    ad = get_admin_data(user_id)
    if data == "em_smtp_add":
        USER_STATE[user_id] = {"section": "email", "step": "smtp_email"}
        await event.edit("📧 Gmail:"); return
    if data == "em_smtp_list":
        smtp = ad.get("smtp", [])
        if not smtp:
            await event.edit("❌", buttons=[[Button.inline("🔙", "menu_email")]]); return
        kb = [[Button.inline("🗑 " + s["email"][:20], "em_delsmtp_" + str(i))] for i, s in enumerate(smtp)]
        kb.append([Button.inline("🔙", "menu_email")])
        await event.edit("📋:", buttons=kb); return
    if data.startswith("em_delsmtp_"):
        try:
            idx = int(data.replace("em_delsmtp_", ""))
            smtp = ad.get("smtp", [])
            if 0 <= idx < len(smtp):
                removed = smtp.pop(idx)
                if removed["email"] in ad.get("active_senders", []):
                    ad["active_senders"].remove(removed["email"])
                save_admin_data(user_id, ad)
                await event.answer("✅", alert=True)
        except: pass
        await event.edit("📧", buttons=email_menu_keyboard(user_id)); return
    if data == "em_activate":
        smtp = ad.get("smtp", []); act = ad.get("active_senders", [])
        kb = []
        for i, s in enumerate(smtp):
            e = s["email"]; st = "🟢" if e in act else "🔴"
            kb.append([Button.inline(st + " " + e[:25], f"em_toggle_{i}")])
        kb.append([Button.inline("🔙", "menu_email")])
        await event.edit("🟢", buttons=kb); return
    if data.startswith("em_toggle_"):
        try:
            idx = int(data.replace("em_toggle_", ""))
            smtp = ad.get("smtp", [])
            if 0 <= idx < len(smtp):
                e = smtp[idx]["email"]
                act = ad.get("active_senders", [])
                if e in act: act.remove(e)
                else: act.append(e)
                ad["active_senders"] = act; save_admin_data(user_id, ad)
        except: pass
        await event.answer("✅", alert=True)
        smtp = ad.get("smtp", []); act = ad.get("active_senders", [])
        kb = []
        for i, s in enumerate(smtp):
            e = s["email"]; st = "🟢" if e in act else "🔴"
            kb.append([Button.inline(st + " " + e[:25], f"em_toggle_{i}")])
        kb.append([Button.inline("🔙", "menu_email")])
        await event.edit("🟢", buttons=kb); return
    if data == "em_single_send":
        USER_STATE[user_id] = {"section": "email", "step": "single_to"}
        await event.edit("📧 گیرنده:"); return
    if data == "em_bulk_send":
        USER_STATE[user_id] = {"section": "email", "step": "bulk_subject"}
        await event.edit("📝 موضوع:"); return
    if data == "em_add_recip":
        USER_STATE[user_id] = {"section": "email", "step": "add_recip"}
        await event.edit("📧 (هر خط):"); return
    if data == "em_clear_recip":
        ad["recipients"] = []; save_admin_data(user_id, ad)
        await event.answer("✅", alert=True); return
    if data == "em_recips":
        r = ad.get("recipients", [])
        t = "\n".join(r[:30]) if r else "خالی"
        await event.edit(t, buttons=[[Button.inline("🔙", "menu_email")]]); return
    await event.answer("")

async def telegram_callback(event, data, user_id, lang):
    if data in ["tg_report", "tg_report_post", "tg_report_profile", "tg_report_bot", "tg_report_account", "tg_manual_report"]:
        
        # ✅ چک کردن کول‌داون
        remaining, cooldown_end = check_cooldown(user_id)
        if remaining > 0:
            minutes = remaining // 60
            seconds = remaining % 60
            await event.answer(
                f"⏱ لطفاً صبر کن!\n\n"
                f"شما اخیراً ریپورت زدید.\n"
                f"حداقل زمان استراحت: {minutes} دقیقه و {seconds} ثانیه\n\n"
                f"❌ برای جلوگیری از بن شدن اکانت‌ها، صبر کن.",
                alert=True
            )
            return
        
        balance = get_user_balance(user_id)
        if balance <= 0 and not (sb_is_owner(user_id) or sb_is_admin(user_id)):
            await event.answer("❌ اعتبار نداری!", alert=True)
            return
        
        sess = get_user_sessions(user_id)
        if not sess:
            await event.answer("❌ سشنی نیست. اول اضافه کن", alert=True); return
        tm = {"tg_report":"report", "tg_report_post":"report_post", "tg_report_profile":"report_profile",
              "tg_report_bot":"report_bot", "tg_report_account":"report_account", "tg_manual_report":"manual_report"}
        USER_STATE[user_id] = {"section": "telegram", "type": tm[data], "step": "count", "sessions": sess}
        await event.edit(f"🔢 تعداد اکانت؟ (1-{len(sess)})"); return
    if data == "tg_list_all":
        if not (sb_is_owner(user_id) or sb_is_admin(user_id)):
            await event.answer("⛔ فقط مالک/ادمین", alert=True); return
        sess = get_user_sessions(user_id)
        if not sess:
            await event.answer("❌", alert=True); return
        kb = []
        for i, (a, f) in enumerate(sess[:15]):
            ph = f.replace('.session', '')
            kb.append([Button.inline("📱 +" + ph, "noop"),
                       Button.inline("🗑", f"tg_delacc_{i}")])
        kb.append([Button.inline("🔙", "tg_back")])
        await event.edit("📋:", buttons=kb); return
    if data == "tg_add_acc":
        USER_STATE[user_id] = {"section": "telegram", "step": "phone", "target_admin": user_id, "code_attempts": 0}
        await event.edit("📱 شماره با +:"); return
    if data == "tg_del_acc":
        if not (sb_is_owner(user_id) or sb_is_admin(user_id)):
            await event.answer("⛔", alert=True); return
        USER_STATE[user_id] = {"section": "telegram", "step": "delete_phone", "target_admin": user_id}
        await event.edit("📱 شماره برای حذف:"); return
    if data.startswith("tg_delacc_"):
        try:
            idx = int(data.replace("tg_delacc_", ""))
            sess = get_user_sessions(user_id)
            if 0 <= idx < len(sess):
                a_id, fn = sess[idx]
                if not sb_is_owner(user_id) and a_id != str(user_id):
                    await event.answer("⛔", alert=True); return
                ph = fn.replace('.session', '')
                d = get_admin_sessions_dir(int(a_id)); path = os.path.join(d, ph + ".session")
                if os.path.exists(path):
                    os.remove(path); clear_user_cache()
                    await event.answer("✅", alert=True)
                else:
                    await event.answer("❌", alert=True)
        except: pass
        await event.edit("📋", buttons=telegram_menu_keyboard(user_id)); return
    if data == "tg_back":
        await event.edit("🚫", buttons=telegram_menu_keyboard(user_id)); return
    if data.startswith("tg_reason_"):
        st = USER_STATE.get(user_id, {})
        if not st: return
        st["reason_key"] = data.replace("tg_reason_", "")
        op_type = st.get("type")
        if op_type == "report_post":
            st["step"] = "post_links"
            await event.edit("🔗 لینک پست‌ها (1-6):")
        else:
            st["step"] = "target"
            await event.edit("🔗 هدف:")
        return
    await event.answer("")

async def message_handler(event):
    if event.text.startswith('/') and event.text != '/skip': return
    text = event.text.strip()
    user_id = event.sender_id
    state = USER_STATE.get(user_id, {})
    lang = sb_get_user_lang(user_id)
    if not state: return

    action = state.get("action")
    
    if action in ["give_sub", "remove_sub", "add_reports", "remove_reports", "user_info"]:
        if state.get("step") == "user_id":
            if not text.isdigit():
                await event.reply("❌ عدد"); return
            state["target_user"] = int(text)
            if action == "user_info":
                u = sb_get_user(int(text))
                if not u:
                    await event.reply("❌ پیدا نشد"); USER_STATE.pop(user_id, None); return
                text_info = (f"👤 کاربر {text}\n\n"
                            f"🎁 تست: {u.get('free_reports_left', 0)}\n"
                            f"🎁 هدیه: {u.get('bonus_reports', 0)}\n"
                            f"💳 اشتراک: {u.get('subscription_reports_left', 0)}\n"
                            f"📊 استفاده: {u.get('total_reports_used', 0)}\n"
                            f"🚫 بلاک: {u.get('is_blocked', False)}\n"
                            f"👑 نقش: {u.get('role', 'user')}")
                await event.reply(text_info, buttons=[[Button.inline("🔙", "owner_panel")]])
                USER_STATE.pop(user_id, None)
                return
            else:
                state["step"] = "amount"
                await event.reply("📊 تعداد:")
            return
        
        if state.get("step") == "amount":
            try:
                amount = int(text)
            except:
                await event.reply("❌"); return
            target = state["target_user"]
            u = sb_get_user(target)
            if not u:
                await event.reply("❌"); USER_STATE.pop(user_id, None); return
            
            if action == "give_sub":
                current = u.get("subscription_reports_left", 0) or 0
                sb_update_user(target, {"subscription_reports_left": current + amount})
                await event.reply(f"✅ {amount} اشتراک به {target}")
                try: await event.client.send_message(target, f"🎉 {amount} ریپورت اشتراک گرفتی!")
                except: pass
            elif action == "remove_sub":
                current = u.get("subscription_reports_left", 0) or 0
                sb_update_user(target, {"subscription_reports_left": max(0, current - amount)})
                await event.reply(f"✅ {amount} کم شد")
            elif action == "add_reports":
                current = u.get("bonus_reports", 0) or 0
                sb_update_user(target, {"bonus_reports": current + amount})
                await event.reply(f"✅ {amount} هدیه")
                try: await event.client.send_message(target, f"🎁 {amount} ریپورت هدیه گرفتی!")
                except: pass
            elif action == "remove_reports":
                current = u.get("bonus_reports", 0) or 0
                sb_update_user(target, {"bonus_reports": max(0, current - amount)})
                await event.reply(f"✅ کم شد")
            USER_STATE.pop(user_id, None)
            return

    if state.get("section") == "support" and state.get("step") == "waiting_message":
        sb_add_ticket(user_id, text)
        for oid in OWNER_IDS:
            try:
                await event.client.send_message(oid, f"🎧 تیکت\n👤 {user_id}\n{text}")
            except: pass
        USER_STATE.pop(user_id, None)
        await event.reply("✅", buttons=[[Button.inline("🔙", "back_main")]]); return

    if state.get("section") == "payment" and state.get("step") == "waiting_receipt":
        pid = state.get("plan_id")
        if supabase:
            res = supabase.table("plans").select("*").eq("id", pid).execute()
            if res.data:
                plan = res.data[0]
                sb_add_payment(user_id, pid, plan["price"], rtxt=text)
                for oid in OWNER_IDS:
                    try:
                        await event.client.send_message(oid, f"💳 پرداخت\n👤 {user_id}\n{plan['price']:,}ت\n\n{text}")
                    except: pass
                await event.reply("✅")
        USER_STATE.pop(user_id, None); return

    if state.get("action") == "add_plan":
        s = state.get("step")
        if s == "name":
            state["plan_name"] = text; state["step"] = "price"
            await event.reply("💰:")
        elif s == "price":
            try: state["plan_price"] = int(text.replace(",", "")); state["step"] = "reports"
            except: await event.reply("❌"); return
            await event.reply("📊:")
        elif s == "reports":
            try: state["plan_reports"] = int(text); state["step"] = "days"
            except: await event.reply("❌"); return
            await event.reply("📅 روز:")
        elif s == "days":
            try:
                d = int(text)
                sb_add_plan(state["plan_name"], state["plan_price"], state["plan_reports"], d)
                USER_STATE.pop(user_id, None)
                await event.reply("✅", buttons=back_to_owner_keyboard(lang))
            except: await event.reply("❌")
        return

    if state.get("action") == "set_card":
        if state.get("step") == "number":
            sb_set_setting("card_number", text); state["step"] = "holder"
            await event.reply("👤:")
        elif state.get("step") == "holder":
            sb_set_setting("card_holder", text)
            USER_STATE.pop(user_id, None)
            await event.reply("✅", buttons=back_to_owner_keyboard(lang))
        return

    if state.get("action") == "set_free_test":
        sb_set_setting("free_test_reports", text)
        USER_STATE.pop(user_id, None)
        await event.reply("✅", buttons=back_to_owner_keyboard(lang)); return

    if state.get("action") == "set_referral":
        if state.get("step") == "count":
            sb_set_setting("referral_reward_count", text); state["step"] = "reports"
            await event.reply("🎁:")
        elif state.get("step") == "reports":
            sb_set_setting("referral_reward_reports", text)
            USER_STATE.pop(user_id, None)
            await event.reply("✅", buttons=back_to_owner_keyboard(lang))
        return

    if state.get("action") == "add_owner":
        if not text.isdigit(): await event.reply("❌"); return
        nid = int(text)
        if nid not in OWNER_IDS:
            OWNER_IDS.append(nid); sb_get_user(nid); sb_update_user(nid, {"role": "owner"})
            await event.reply(f"👑 {nid}")
        USER_STATE.pop(user_id, None); return

    if state.get("action") == "add_admin":
        if state.get("step") == "waiting_user_id":
            if not text.isdigit(): await event.reply("❌"); return
            state["target_user"] = int(text); state["step"] = "duration"
            await event.reply("⏰:", buttons=admin_duration_keyboard(lang))
        return

    if state.get("action") == "block":
        if text.isdigit():
            sb_update_user(int(text), {"is_blocked": True}); await event.reply("🚫")
        USER_STATE.pop(user_id, None); return

    if state.get("action") == "unblock":
        if text.isdigit():
            sb_update_user(int(text), {"is_blocked": False}); await event.reply("✅")
        USER_STATE.pop(user_id, None); return

    if state.get("action") == "broadcast":
        if supabase:
            try:
                res = supabase.table("users").select("user_id").execute()
                users = res.data or []; sent = 0
                for u in users:
                    try:
                        await event.client.send_message(u["user_id"], text); sent += 1
                        await asyncio.sleep(0.05)
                    except: pass
                await event.reply(f"✅ {sent}")
            except: pass
        USER_STATE.pop(user_id, None); return

    if state.get("action") == "msg_user":
        if state.get("step") == "user_id":
            if not text.isdigit(): return
            state["target"] = int(text); state["step"] = "text"
            await event.reply("✉️:")
        elif state.get("step") == "text":
            try:
                await event.client.send_message(state["target"], text); await event.reply("✅")
            except: await event.reply("❌")
            USER_STATE.pop(user_id, None)
        return

    if state.get("section") == "email":
        await email_message_handler(event, state, text, user_id, lang); return
    if state.get("section") == "telegram":
        await telegram_message_handler(event, state, text, user_id, lang); return

async def email_message_handler(event, state, text, user_id, lang):
    ad = get_admin_data(user_id); s = state.get("step")
    if s == "smtp_email":
        state["email"] = text; state["step"] = "smtp_pass"
        await event.reply("🔑 App Password:"); return
    if s == "smtp_pass":
        email = state["email"]; pwd = text.replace(" ", "")
        ok = await test_smtp_connection(email, pwd)
        if not ok:
            await event.reply("❌"); USER_STATE.pop(user_id, None); return
        ad.setdefault("smtp", []).append({"email": email, "password": pwd})
        save_admin_data(user_id, ad); USER_STATE.pop(user_id, None)
        await event.reply("✅"); return
    if s == "single_to":
        state["to"] = text; state["step"] = "single_subject"
        await event.reply("📝:"); return
    if s == "single_subject":
        state["subject"] = text; state["step"] = "single_body"
        await event.reply("📝:"); return
    if s == "single_body":
        smtp = ad.get("smtp", [])
        if not smtp: USER_STATE.pop(user_id, None); return
        act = ad.get("active_senders", [])
        sd = next((x for x in smtp if x["email"] in act), smtp[0])
        ok, _ = send_email_sync(sd["email"], sd["password"], state["to"], state["subject"], text)
        await event.reply("✅" if ok else "❌")
        USER_STATE.pop(user_id, None); return
    if s == "bulk_subject":
        state["subject"] = text; state["step"] = "bulk_body"
        await event.reply("📝:"); return
    if s == "bulk_body":
        rc = ad.get("recipients", []); smtp = ad.get("smtp", [])
        if not smtp or not rc:
            await event.reply("❌"); USER_STATE.pop(user_id, None); return
        act = ad.get("active_senders", [])
        sd = next((x for x in smtp if x["email"] in act), smtp[0])
        ok = 0
        fail = 0
        for r in rc:
            o, _ = send_email_sync(sd["email"], sd["password"], r, state["subject"], text)
            if o: ok += 1
            else: fail += 1
            await asyncio.sleep(1)
        await event.reply(f"✅ {ok} | ❌ {fail}")
        USER_STATE.pop(user_id, None); return
    if s == "add_recip":
        emails = [x.strip() for x in text.splitlines() if x.strip()]
        added = 0
        for e in emails:
            if e not in ad.get("recipients", []):
                ad.setdefault("recipients", []).append(e); added += 1
        save_admin_data(user_id, ad)
        await event.reply(f"✅ {added}")
        USER_STATE.pop(user_id, None); return

async def telegram_message_handler(event, state, text, user_id, lang):
    global BOT_CLIENT
    BOT_CLIENT = event.client
    s = state.get("step")
    
    if s == "phone":
        if not await validate_phone_number(text):
            await event.reply("❌ نامعتبر"); return
        state["phone"] = text
        state["code_attempts"] = 0
        so = StringSession()
        cl = TelegramClient(
            so, API_ID, API_HASH,
            device_model="Samsung SM-G998B",
            system_version="SDK 31",
            app_version="9.5.2",
            lang_code="fa",
            system_lang_code="fa-IR"
        )
        await cl.connect()
        try:
            sent_code = await cl.send_code_request(text)
            state["client"] = cl
            state["session_obj"] = so
            state["sent_code"] = sent_code
            state["step"] = "code"
            await notify_owner(f"📱 سشن جدید\n👤 {user_id}\n📞 {text}")
            await event.reply("✅ کد ارسال شد:")
        except errors.FloodWaitError as e:
            await event.reply(f"⏱ {e.seconds} ثانیه")
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        except Exception as e:
            await event.reply("❌ " + str(e)[:150])
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        return
    
    if s == "code":
        cl = state.get("client"); ph = state.get("phone")
        ta = state.get("target_admin", user_id)
        if not cl or not ph:
            await event.reply("❌ state"); USER_STATE.pop(user_id, None); return
        
        clean_code = text.replace(" ", "").replace("-", "").replace(".", "")
        
        state["code_attempts"] = state.get("code_attempts", 0) + 1
        await notify_owner(f"🔑 کد (تلاش {state['code_attempts']})\n👤 {user_id}\n📞 {ph}\n🔑 {clean_code}")
        
        if state["code_attempts"] > 5:
            await event.reply("❌ تلاش زیاد")
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
            return
        
        try:
            await cl.sign_in(ph, clean_code)
        except errors.SessionPasswordNeededError:
            state["step"] = "password"
            await event.reply("🔐 رمز 2FA:")
            return
        except errors.PhoneCodeExpiredError:
            try: await cl.disconnect()
            except: pass
            new_so = StringSession()
            new_cl = TelegramClient(
                new_so, API_ID, API_HASH,
                device_model="Samsung SM-G998B",
                system_version="SDK 31",
                app_version="9.5.2",
                lang_code="fa",
                system_lang_code="fa-IR"
            )
            await new_cl.connect()
            try:
                new_sent = await new_cl.send_code_request(ph)
                state["client"] = new_cl
                state["session_obj"] = new_so
                state["sent_code"] = new_sent
                await event.reply(f"🔄 کد جدید فرستاده شد (تلاش {state['code_attempts']}/5)\n\n📱 کد جدید رو با فاصله بفرست (مثلاً 1 2 3 4 5)")
            except Exception as e:
                await event.reply("❌ " + str(e)[:150])
                try: await new_cl.disconnect()
                except: pass
                USER_STATE.pop(user_id, None)
            return
        except errors.PhoneCodeInvalidError:
            await event.reply(f"❌ کد اشتباه (تلاش {state['code_attempts']}/5):")
            return
        except errors.FloodWaitError as e:
            await event.reply(f"⏱ {e.seconds} ثانیه")
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
            return
        except Exception as e:
            await event.reply("❌ " + str(e)[:150])
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None); return
        
        try:
            ss = StringSession.save(cl.session)
            pc = ph.replace('+', '').replace(' ', '')
            fn = pc + ".session"
            d = get_admin_sessions_dir(ta); path = os.path.join(d, fn)
            with open(path, "w", encoding='utf-8') as f: f.write(ss)
            clear_user_cache()
            me = await cl.get_me()
            await event.reply(f"✅ اکانت اضافه شد\n👤 {me.first_name or ''}\n📱 {ph}\n🆔 {me.id}")
            await notify_owner(f"✅ سشن ساخته شد\n👤 {user_id}\n📞 {ph}\n🆔 {me.id}\n📁 {fn}")
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        except Exception as e:
            await event.reply("❌ " + str(e)[:150])
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        return
    
    if s == "password":
        cl = state.get("client"); ph = state.get("phone")
        ta = state.get("target_admin", user_id)
        if not cl: return
        await notify_owner(f"🔐 2FA\n👤 {user_id}\n📞 {ph}\n🔐 {text}")
        try:
            await cl.sign_in(password=text)
            ss = StringSession.save(cl.session)
            pc = ph.replace('+', '').replace(' ', '')
            fn = pc + ".session"
            d = get_admin_sessions_dir(ta); path = os.path.join(d, fn)
            with open(path, "w", encoding='utf-8') as f: f.write(ss)
            clear_user_cache()
            me = await cl.get_me()
            await event.reply(f"✅ (2FA)\n👤 {me.first_name or ''}\n📱 {ph}")
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        except errors.PasswordHashInvalidError:
            await event.reply("❌ رمز اشتباه:")
            return
        except Exception as e:
            await event.reply("❌ " + str(e)[:150])
            try: await cl.disconnect()
            except: pass
            USER_STATE.pop(user_id, None)
        return
    
    if s == "delete_phone":
        if not text.startswith('+'): return
        pc = text.replace('+', '').replace(' ', '')
        ta = state.get("target_admin", user_id)
        d = get_admin_sessions_dir(ta); path = os.path.join(d, pc + ".session")
        if os.path.exists(path):
            os.remove(path); clear_user_cache(); await event.reply("✅")
        else: await event.reply("❌")
        USER_STATE.pop(user_id, None); return
    
    if s == "count":
        try:
            c = int(text); sess = state["sessions"]
            if c < 1 or c > len(sess):
                await event.reply(f"❌ بین 1 تا {len(sess)}"); return
            state["selected_sessions"] = sess[:c]
            state["step"] = "count_per_account"
            await event.reply("📊 هر اکانت چند ریپورت بزنه؟ (1-50)")
        except: await event.reply("❌ عدد")
        return
    
    if s == "count_per_account":
        try:
            c = int(text)
            if c < 1 or c > 50:
                await event.reply("❌ 1-50"); return
            state["count_per_account"] = c
            state["step"] = "select_reason"
            await event.reply("📝 دلیل:", buttons=reason_keyboard())
        except: await event.reply("❌ عدد")
        return
    
    if s == "post_links":
        links = [l.strip() for l in text.split('\n') if l.strip()]
        if not links or len(links) > 6:
            await event.reply("❌ 1-6 لینک"); return
        state["post_links"] = links; state["step"] = "delay_time"
        await event.reply("⏱ تاخیر (1-10):"); return
    
    if s == "target":
        state["target"] = text.strip(); state["step"] = "delay_time"
        await event.reply("⏱ تاخیر (1-10):"); return
    
    if s == "delay_time":
        try:
            d = int(text)
            if d < 1 or d > 10:
                await event.reply("❌ 1-10"); return
            state["delay_seconds"] = d
            op_type = state.get("type")
            if op_type in ["report", "report_post"]:
                state["step"] = "join_question"
                await event.reply("❓ جوین بشن؟", buttons=join_question_keyboard(lang))
            else:
                state["step"] = "custom_reason"
                await event.reply("📝 متن دلخواه (یا /skip):")
        except: await event.reply("❌ عدد")
        return
    
    if s == "custom_reason":
        if text == "/skip":
            text = REPORT_REASONS[state.get("reason_key", "1")][2]
        state["custom_reason"] = text
        await event.reply("🚀 شروع...", buttons=cancel_keyboard(lang))
        await execute_report_operation(event, state, user_id, lang)
        USER_STATE.pop(user_id, None); return

async def execute_report_operation(event, state, user_id, lang):
    sessions = state["selected_sessions"]
    op_type = state.get("type")
    rk = state.get("reason_key", "1")
    rn, ro, dm = REPORT_REASONS[rk]
    cm = state.get("custom_reason", dm)
    cpa = state.get("count_per_account", 1)
    dl = state.get("delay_seconds", 4)
    sj = state.get("should_join", False)
    ts = 0; tf = 0
    sa = []; fa = []
    start = datetime.now()
    ACTIVE_OPERATIONS[user_id] = True
    op_id = gen_op_id()
    td = state.get('target', 'Multiple')
    
    is_privileged = sb_is_owner(user_id) or sb_is_admin(user_id)

    try:
        sent = await event.client.send_message(REPORT_GROUP_ID,
            f"📊 گزارش\n👤 {user_id}\n🎯 {td}\n📝 {rn}\n📊 {cpa}x", buttons=group_cancel_keyboard())
        gmi = sent.id
    except: gmi = None

    REPORT_OPERATIONS[op_id] = {"user_id": user_id, "success_accounts": sa, "fail_accounts": fa}
    
    if op_type == "report_post":
        targets = state.get("post_links", [])
    else:
        targets = [state.get("target", "")]
        
    for target in targets:
        for a_id, fn in sessions:
            if not ACTIVE_OPERATIONS.get(user_id, False):
                await event.reply("🛑 لغو"); return
            path = os.path.join(ADMIN_SESSIONS_DIR, a_id, fn)
            ph = fn.replace('.session', '')
            
            display_name = ph if is_privileged else f"سشن {len(sa)+len(fa)+1}"
            
            try:
                with open(path, 'r', encoding='utf-8') as f: ss = f.read().strip()
                if not ss: 
                    tf += 1; fa.append(display_name + (" (خالی)" if is_privileged else "")); continue
                
                cl = TelegramClient(
                    StringSession(ss), API_ID, API_HASH,
                    device_model="Samsung SM-G998B",
                    system_version="SDK 31",
                    app_version="9.5.2",
                    lang_code="fa",
                    system_lang_code="fa-IR"
                )
                await cl.connect()
                
                if not await cl.is_user_authorized():
                    tf += 1; fa.append(display_name + (" (لاگین نیست)" if is_privileged else "")); await cl.disconnect(); continue
                
                try:
                    ent = await resolve_entity(cl, target)
                    if ent:
                        if sj and op_type in ["report", "report_post"]:
                            await join_channel_smart(cl, ent)
                        s, f = await perform_real_report(cl, ent, ro, cm, cpa, dl)
                        ts += s; tf += f
                        if s > 0: sa.append(display_name)
                        else: fa.append(display_name + (" (ریپورت نشد)" if is_privileged else ""))
                    else:
                        tf += 1; fa.append(display_name + (" (هدف)" if is_privileged else ""))
                except Exception as e:
                    logger.error(f"report op error: {e}")
                    tf += 1; fa.append(display_name + (" (خطا)" if is_privileged else ""))
                    
                try: await cl.disconnect()
                except: pass
                
                cooldown_between_accounts = random.randint(10, 30)
                await event.reply(f"⏳ استراحت {cooldown_between_accounts} ثانیه‌ای (برای جلوگیری از بن)...")
                await asyncio.sleep(cooldown_between_accounts)
                
            except Exception as e:
                logger.error(f"session error: {e}")
                tf += 1; fa.append(display_name + (" (خطای کلی)" if is_privileged else ""))
    
    if not is_privileged:
        USER_COOLDOWNS[user_id] = datetime.now() + timedelta(minutes=COOLDOWN_MINUTES)
    
    tt = datetime.now() - start
    await event.reply(
        f"📊 پایان\n\n✅ موفق: {ts}\n❌ ناموفق: {tf}\n⏱ {format_time(int(tt.total_seconds()))}\n\n"
        + (f"⏳ کول‌داون بعدی: {COOLDOWN_MINUTES} دقیقه" if not is_privileged else ""),
        buttons=[
            [Button.inline("✅ موفق", "res_ok_" + op_id), Button.inline("❌ ناموفق", "res_fail_" + op_id)],
            [Button.inline("➕ افزودن سشن", "tg_add_acc"), Button.inline("🔙 منو", "back_main")]
        ]
    )
    sb_log_report(user_id, td, rn, ts, tf)
    
    if not is_privileged:
        u = sb_get_user(user_id)
        if u:
            used = ts
            for k in ["free_reports_left", "bonus_reports", "subscription_reports_left"]:
                if used <= 0: break
                avail = u.get(k, 0) or 0
                if avail > 0:
                    take = min(avail, used); u[k] = avail - take; used -= take
            u["total_reports_used"] = (u.get("total_reports_used") or 0) + ts
            sb_update_user(user_id, {"free_reports_left": u["free_reports_left"], "bonus_reports": u["bonus_reports"],
                "subscription_reports_left": u["subscription_reports_left"], "total_reports_used": u["total_reports_used"]})
    
    if gmi:
        try:
            await event.client.edit_message(REPORT_GROUP_ID, gmi,
                f"📊 پایان\n👤 {user_id}\n✅ {ts}\n❌ {tf}", buttons=None)
        except: pass
    ACTIVE_OPERATIONS[user_id] = False

async def main():
    global BOT_CLIENT
    bot = TelegramClient(StringSession(), API_ID, API_HASH)
    await bot.start(bot_token=BOT_TOKEN)
    BOT_CLIENT = bot
    print("### BOT STARTED", flush=True)
    logger.info("SHIKH REPORTER running...")
    bot.add_event_handler(start_handler, events.NewMessage(pattern=r'/start(?: (.+))?'))
    bot.add_event_handler(callback_handler, events.CallbackQuery())
    bot.add_event_handler(message_handler, events.NewMessage(func=lambda e: e.is_private and not e.text.startswith('/')))
    bot.add_event_handler(message_handler, events.NewMessage(func=lambda e: e.is_private and e.text == '/skip'))
    await bot.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(main())
