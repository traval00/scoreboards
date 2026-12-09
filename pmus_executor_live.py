#!/usr/bin/env python3
"""
POLYMARKET US EXECUTOR — LIVE-CAPABLE, SHIPPED LOCKED IN DRY MODE
(built 2026-11-22). Mirrors the Kalshi executor's safety pattern.

NOV 30 2026 — IMPLEMENT-THE-WINNING-SIDE (Travell's order):
LANES cut to the 8 lanes the paper book proves (BTC/ETH/SOL/XRP
5m + 15m). The four 1H lanes came out — BTC1H has zero paper
settles ever; the other 1H lanes stand on one settle each.
Nothing else changed: $1.00 stake, PRICE_CAP 0.85, the tier
settings, the VET FEED, tick snap and MAX_OPEN all stay
exactly as frozen Nov 29.

MICRO SIZING (2026-11-30, Travell's order — "do the same
micro tune for Polymarket" as today's Kalshi build): the
ladder's smallest play costs ~$0.70+ (floor($1.00 / price)
contracts — 2 at 34.5c is $0.69), so at the $0.18 buying
power in Travell's Nov 30 console photo the balance guard
skipped every pick: the bot could never fire, even on a
seat it could afford ONE contract of. Now, when buying
power is under $1.00 (MICRO_BP_USD — the ladder's
bottom-rung stake), the two balance guards size the order
down to what the balance covers: contracts = floor(buying
power / final price), minimum 1 whenever one contract
fits, and the fit runs on COST ALONE — the modeled fee
(0.095 x C x p x (1-p)) is still computed and logged, but
at $0.18 any fee-inclusive fit blocks every seat; that is
the same arithmetic that forced the choice on Kalshi. A
market's own minimumTradeQty is still honored: if the
minimum fits the balance the size rises to it, if not the
pick skips. At or above $1.00 buying power nothing about
sizing changes — the ladder runs exactly as before. DRY
mode has no balance and is untouched. No take-profit in
this build (that is Kalshi-only, Travell's order).

NOTIONAL ANCHOR VARIANT (built 2026-11-24, Travell's order —
the pump fix, same as the Kalshi notional variant).

$4 STAKE VARIANT (built 2026-11-25, Orion's prep on Travell's
"bump it another dollar" — swap gated on the account crossing
$50, per the stake ladder). Identical to the $3 file except
STAKE_USD 3.00 -> 4.00: every sizing, cost, fee-guard and
balance check runs off the $4 stake.

BUILD-UP VARIANT (built 2026-11-26, Travell's direct order):
the stake follows the ACCOUNT BALANCE, not a fixed number.
The balance got knocked down to ~$4, so the robot buys small
and climbs as the account rebuilds:
    buying power under $15  -> $1.00 stake
    $15 to $29.99           -> $2.00
    $30 to $49.99           -> $3.00
    $50 and up              -> $4.00
The executor caches the buying power from its own balance
checks (st["last_bp"]); until the first check lands it uses
the $1 step. Every other safety is untouched: DRY-by-config,
STOP.txt, resting bids, balance guard before every order,
tier caps, fee guards. STAKE_USD below is now only the TOP
step of the ladder.
Copy this file over pmus_executor_live.py to swap it in;
keep the $1 notional file as rollback. The bid
limit is anchored at the scout's called price; the tier cap
is a ceiling only. The wide bid is OFF and the +2c bump is
gone. Everything else is the live file, unchanged — see
prepare_order for the one behavior change. FEE ASSUMPTION:
taker fee = 0.095 x contracts x p x (1 - p) (Tier 1,
matches the market payloads); the fee may never exceed half
a trade's max win (fee/max-win = 0.095 x p, at most 8.1%
at the 85c ceiling, so the guard never binds today — it
fails closed if fees or caps ever change). No settlement
fee is modeled. Copy this file over pmus_executor_live.py
to swap it in; keep the old file as rollback.

WHAT THIS DOES:
  Watches the Polymarket US scout v2's state file
  (us_scout_v2_state.json — the scout's "positions" list is its
  signal book). Every time the scout books a NEW paper signal on
  an allowed coin, this executor acts under the MICRO limits
  below. When the scout's matching settled entry lands (graded
  by the exchange's own /settlement endpoint — no proxy), the
  executor closes its tracked position and books the P&L.

MODES (set by MODE in pmus_config.txt, in THIS folder):
  MODE=DRY  (how this ships — the default if the config file is
      missing entirely)
      No real orders. No network calls of any kind — the SDK is
      never even imported. The executor just writes down the
      orders it WOULD place. No key and no secret are needed.
  MODE=LIVE
      Real money. The executor reads pmus_config.txt (Key ID +
      the name of the secret file, which must also live in this
      folder), builds the official polymarket-us SDK client
      (the SDK does the Ed25519 signing), checks the account's
      buying power before every order, and places real LIMIT
      orders on Polymarket US.
      *** Flipping MODE to LIVE is a step Travell does WITH
      Orion, never alone. ***
  Fail-closed rule: a live order is IMPOSSIBLE unless MODE=LIVE
  AND the config file exists AND the Key ID is filled in AND
  the secret file exists and decodes as an Ed25519 secret.
  Any gap = a plain-English PROBLEM message and the executor
  either runs DRY (config missing) or exits (config says LIVE
  but the key setup is broken). It never guesses.

KILL SWITCH:
  If a file named STOP.txt exists in this folder, every new
  signal is skipped. Create STOP.txt to stop new orders; delete
  it to allow them again. (Already-open positions still settle.)

MICRO LIMITS:
  * Stake per order: $3.00 -> contracts = floor(3.00 / price)
  * Wide bid — OFF in this variant (see NOTIONAL ANCHOR
    above). Was (2026-11-22, Travell's GO — replaces the flat
    +2c bump after the bump build also went 0-for-2, six
    straight live orders unfilled): the IOC bids up to the
    scout's fair value (its model probability for the side)
    minus a 2c edge floor, never above the 70c cap and never
    below the old +2c bump, so the order has the whole
    doctrine-approved range to find a fill; all sizing runs
    off the bid price, so the stake cap still holds
  * Coins: BTC / ETH / SOL / XRP (the scout v2 lanes)
  * Max 3 open positions at a time
  * Same market already open -> skip
  * Window nearly over (< 15s left) or already closed -> skip;
    stale signals are never chased
  * Daily loss stop: NONE — Travell's standing order. The box
    runs all day; the balance guard still skips any order the
    account cannot cover.
  * MULTI-PICK (2026-11-23, Travell's tap — the premium
    scout now books up to 3 picks per window and the stake
    dropped $2 -> $1): new picks sharing one window are
    handled as a group (handle_signal_group). Each pick gets
    ONE resting GTC order at its own tier-capped limit —
    all placed first, guarded by one buying-power read with
    per-pick cost+fee reserved against it, MAX_OPEN slots
    consumed as orders are placed — then the live orders
    are polled together every RESTING_POLL_S seconds and
    their unfilled remainders cancelled at
    RESTING_CANCEL_LEFT seconds left, with race-fills
    booked per order. The IOC heat loop remains the
    per-pick fallback when a resting bid cannot be placed,
    exactly as in the single-pick flow.

  * FILL FIX (2026-11-28, Travell's order — "be more like
    the paper bot"): before any order is placed, the
    executor reads the LIVE ask from the gateway BBO feed
    (the same feed the scout prices off) and reprices the
    order at min(live ask, tier cap), resizing off the
    taken price. Paper books at the scout's price the
    instant a pick fires; a resting bid at that price
    mostly filled only when the price fell to it — when
    the pick was souring — while the good picks ran.
    Taking the market up to the cap is the fix. The cap
    never moves; the scout-price anchor remains the
    fallback when the book cannot be read.

ORDER SHAPE (verified against docs.polymarket.us + the official
polymarket-us Python SDK v2.4.1 source, 2026-11-22):
  * POST /v1/orders via client.orders.create({...}).
  * price.value is ALWAYS the YES-side price, whatever side we
    buy. Buying NO at price X sends value (1.00 - X) with
    intent ORDER_INTENT_BUY_SHORT. Buying YES sends the price
    itself with ORDER_INTENT_BUY_LONG.
  * type ORDER_TYPE_LIMIT, manualOrderIndicator
    MANUAL_ORDER_INDICATOR_AUTOMATIC (required for a bot).
    TIF: the primary order is a RESTING bid with tif
    TIME_IN_FORCE_GOOD_TILL_CANCEL at the same capped limit,
    polled every ~3s and cancelled at 15s left / on STOP.txt;
    the IOC form (TIME_IN_FORCE_IMMEDIATE_OR_CANCEL) remains
    as the heat-loop fallback when a resting bid cannot be
    placed.
  * Minimum size and price tick are PER-MARKET fields
    (minimumTradeQty, orderPriceMinTickSize) read from the
    market payload before ordering. A price off its tick is
    rejected by the exchange, never rounded — so this executor
    SKIPS an off-tick price and logs why; it never rounds one.
  * Fees are charged by the exchange on fills; modeled here
    for bookkeeping as taker fee = 0.095 x contracts x p x
    (1 - p) (Tier 1 coefficient, matches the market payloads).
  * IDEMPOTENCY NOTE: the REST API supports an Idempotency-Key
    header, but the official Python SDK (v2.4.1) exposes NO way
    to send one (its own retry module says order POSTs are
    never retried "because the API has no idempotency key").
    Protection here is the same discipline as the Kalshi
    executor: every order is placed EXACTLY ONCE and never
    retried — an unclear outcome is logged for a human check,
    never re-sent. A unique key is still generated per order
    and recorded in the log/state so every placement is
    traceable.

FILES:
  Reads : pmus_config.txt in this folder (MODE / KEY_ID /
          SECRET_FILE) + the secret file it names (LIVE only)
  Reads : the scout v2 state file — default
          ../polymarket-us/us_scout_v2_state.json relative to
          this folder; override with the PMUS_SCOUT_STATE
          environment variable
  Writes: pmus_executor_log.md and pmus_executor_state.json
          in this folder
"""
import base64
import csv
import json
import math
import os
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

# ============================== CONFIG ==============================
# These mirror the Kalshi executor's constants. MODE and the key
# setup come from pmus_config.txt (see load_config below).

LANES = ["BTC", "ETH", "SOL", "XRP",
         "BTC15", "ETH15", "SOL15", "XRP15"]  # coins the executor acts on; a scout position whose coin is not listed here is skipped. 1H LANES CUT Nov 30 per Travell's implement-the-winning-side order (1H lanes unproven in the paper book: BTC1H zero paper settles ever; ETH/SOL/XRP 1H one settle each). The proven premium book is 5m + 15m; the signal file still writes its 1H calls, this executor now skips them.
# BTC CUT 2026-11-29 ~14:52 CT (Travell's direct order — "I don't want BTC on the bot", after a five-straight live loss streak on BTC calls): BTC/BTC15/BTC1H removed from LANES. The vet still paper-grades BTC and the signal file still writes its calls; this executor refuses them live. ETH/SOL/XRP (5m/15m/1H) stay live.
# BTC RESTORED 2026-11-29 ~17:20 CT (Travell's direct order — "put Bitcoin back in", as BTC started moving at the 5 PM open and the vet ripped three straight paper wins on the slide): BTC/BTC15/BTC1H back in LANES — all 12 lanes live again, the full book (vet + premium) drives the bot.
# ETH RESTORED 2026-11-29 ~14:50 CT on Travell's order ("I wanted the whole damn thing in there" — the whole premium book drives live, and the book calls ETH): ETH/ETH15/ETH1H back in LANES on THIS Polymarket executor, overriding the 2026-11-28 ~21:57 CT cut for PMUS only. The Kalshi executor's ETH cut is untouched.
STAKE_USD = 1.00          # stake per order — CUT $2 -> $1 on Travell's order 2026-11-28 ~22:04 CT (both live bots to $1). History: $1 at launch; bumped $1 -> $2 on Travell's word 2026-11-23 ~05:50 CT (the ~$35 balance sat on the $2 step of his Nov 21 stake ladder, $25-$49 -> $2); cut back $2 -> $1 on Travell's tap 2026-11-23 ~09:37 CT, paired with up-to-3-picks-per-window on the premium scout — smaller bets, more shots per window; bumped $1 -> $3 on Travell's word 2026-11-24 ~21:15 CT; $4 variant built 2026-11-25, swap gated on balance >= $50; flat $1.50 in the STRAIGHT build (Nov 27); STEPPED $1.50 -> $2.00 on Travell's word 2026-11-28 (walk-the-money-up: the live record earned the step).
LADDER = [(200.00, 12.00), (100.00, 7.00), (50.00, 4.00),
          (25.00, 2.00), (0.00, 1.00)]
                          # FULL LADDER RESTORED 2026-12-02
                          # (Travell's order — "$100 in
                          # Polymarket right now... the step up
                          # step down"): his Nov 21 ladder, back
                          # in: <$25 $1 / $25-49 $2 / $50-99 $4 /
                          # $100-199 $7 / $200-399 $12 / $400+
                          # 3% of cash (in ladder_stake below).
                          # Runs BOTH ways — cash drops under a
                          # line, the stake steps back down.
                          # Listed HIGH to LOW: ladder_stake()
                          # returns the first floor the balance
                          # clears. MAX PAY (the caps) never
                          # moves — bigger stakes buy more
                          # contracts, never a worse price.
BUMP_CENTS = 0.02         # RETIRED in this variant (was the
                          # minimum raise over the scout's price)
EDGE_KEEP = 0.02          # RETIRED in this variant (was the
                          # wide bid's edge floor)
PRICE_CAP = 0.85          # FULL-FLOW RESTORE (Nov 28 PM, Travell's order "put the motherfuckers back on Polymarket"): 0.60 -> 0.70 (drought fix, staged but never swapped) -> 0.85. Measured on the premium paper book's last 500 settled: the 60c base cap + 75c tier ceiling REFUSED 340 of 500 paper picks (68% of the flow) — that refusal is why live looked slow next to the paper book. At 0.85 the executor takes every pick the scout books at or under the paper book's own 85c ceiling. Above 85c stays refused on purpose: 91 paper picks there netted +$48 total at $15 stakes — near-locks that pay pennies and risk the whole stake.
TIER_FLOOR = 0.80         # TIERED CAP (Travell's tap, 2026-11-23
                          # ~04:03 CT, on Orion's recommendation):
                          # calls at/above this model probability
                          # get a higher cap — see TIER_HAIRCUT.
                          # Floor LOWERED 0.90 -> 0.80 on Travell's
                          # word 2026-11-28: the premium book's
                          # money concentrates in 60-75c entries, so
                          # strong (80%+) calls may now pay up into
                          # that zone — still never above fair-10c
                          # and never above the 0.75 ceiling, so
                          # every tier fill keeps 10c+ of model edge.
TIER_HAIRCUT = 0.10       # in the tier, the cap is the fair value
                          # minus this (a haircut for the model's
                          # 90s running hot), never above the
                          # absolute TIER_CEILING
TIER_CEILING = 0.85       # FULL-FLOW RESTORE (Nov 28 PM, Travell's order): back to 0.85 so the tier cap stops refusing the 76-85c band the paper book keeps winning (138 settled, 114W-24L last-500). Was 0.75 under Nov 27's return-first build — Travell reversed it tonight after seeing the paper flow: "Polymarket's doing this goddamn thing. Put the motherfuckers back on there."
MAX_OPEN = 8              # max open positions at once — raised 5 -> 8 in the FULL-FLOW RESTORE (Nov 28 PM, Travell's order): with the caps lifted, a 5m group (3 picks) plus a 15m group plus an hourly position can be open at once; at $2 stakes the max open exposure is $16 and the per-order cushion check still guards the real buying power. (Was 5 since the FIRE-EARLIER build 2026-11-23.)
DAILY_LOSS_STOP_USD = 0     # STRAIGHT BUILD (2026-11-28): daily loss guard OFF on Travell's order (0 = disabled per daily_loss_hit). The account balance is the only stop now.  # daily loss guard: stop NEW orders once today's net P&L hits -$10.00 (CT day, from state days). Set 0 to disable. Ported 2026-11-27 from pmus_executor_live_return_metals.py at Travell's tap — ONLY change vs the return-first build; lanes, caps, ETH all unchanged.
FEE_COEF = 0.095          # taker fee coefficient (Tier 1)
MICRO_BP_USD = min(stake for _floor_bp, stake in LADDER)
                          # MICRO SIZING (2026-11-30,
                          # Travell's order): buying power
                          # under this line — the ladder's
                          # bottom-rung stake, $1.00 with the
                          # flattened ladder — puts the order
                          # path in micro mode (see
                          # micro_resize): size to what the
                          # balance covers instead of
                          # skipping every pick. Derived from
                          # LADDER so it follows the ladder if
                          # the ladder ever changes.
POLL_SECONDS = 2          # how often we re-read the scout state
EXIT_TP_CAP = 0.90        # EXITS (2026-12-02 evening, Travell's
                          # order after watching a winner peak
                          # under the old 97 gate and ride to
                          # zero): TAKE PROFIT target per
                          # position = min(2 x entry, this cap).
                          # The kill gate drops 97c -> 90c: a
                          # bid at 90 is banked, period.
EXIT_MID_ASSIST = 0.01    # the mid trigger: mid at the target
                          # with the bid within this much under
                          # it also fires (the spread can hold
                          # the bid a cent under a position
                          # that is effectively at the target).
EXIT_POLL_S = 3           # seconds between bid checks per position
BAILOUT_SECONDS_LEFT = 45  # BAILOUT (2026-12-03, Travell's
                          # order — "death by a thousand cuts"):
                          # inside this many seconds left in the
                          # window, a position whose bid is under
                          # its entry is sold at the bid, period.
                          # A 5m loser collapses to zero in the
                          # final seconds; under the pair alone it
                          # rode there whenever the bid fell
                          # through the stop zone faster than the
                          # 3s poll could catch a fill. The
                          # bailout banks what is left instead.
EXIT_SLIP = 0.03          # EXIT SLIP (2026-12-03, Travell's
RIDE_OUT = True           # RIDE OUT (2026-12-03, Travell's order):
                          # take profit, stop loss and bailout are
                          # ALL OFF — every position rides to
                          # settlement, exactly like the paper book
                          # (the book has no exits, and the book
                          # is the hot one). Flip this one flag
                          # to False to bring the exit pair back.

                          # order after the morning the stop
                          # fired right and sold NOTHING): a
                          # STOP LOSS or BAILOUT sell is priced
                          # this far UNDER the bid so the IOC
                          # actually lands on a fast book. A
                          # sell priced AT the bid kept missing
                          # -- the book moved between the read
                          # and the order, and the position
                          # rode to zero anyway. TAKE PROFIT
                          # sells stay priced at the bid (a
                          # rising book fills those fine).
MIN_SECONDS_LEFT = 30     # skip a signal with less than this left (tightened 15 -> 30, Dec 2, Travell's call)
                          # in its window — never chase stale calls
HEAT_ATTEMPTS = 10        # HEAT (Travell's call, 2026-11-23):
                          # total tries per signal. When an IOC
                          # comes back CONFIRMED empty (filled 0 —
                          # never the unclear case), the shelf in
                          # these 5-minute markets usually refills
                          # within seconds, so re-attack at the
                          # same anchored limit instead of walking
                          # away after one look.
                          # EXTENDED later that night (was 3 tries
                          # / 40s floor): three attacks span only
                          # ~10 seconds, and capped prices often
                          # dip back under the cap mid-window —
                          # the robot had stopped looking before
                          # the dip. Ten attacks at a 4s gap cover
                          # most of the window's remaining life.
HEAT_MIN_LEFT = 20        # re-attack only while at least this
                          # many seconds remain in the window
HEAT_GAP_S = 4            # pause between re-attacks
RESTING_TIF = "TIME_IN_FORCE_GOOD_TILL_CANCEL"
                          # RESTING BID (2026-11-23): the primary
                          # order shape is now ONE resting GTC
                          # limit order at the anchored /
                          # tier-capped limit. The IOC heat loop
                          # above stays as the FALLBACK only. A
                          # resting bid sits in the book the whole
                          # window and catches any dip to the limit;
                          # the IOC snapshots kept missing because
                          # the asks repriced above the cap within
                          # seconds of the pick. (Exact tif string
                          # verified against the docs/SDK research,
                          # 2026-11-22: GOOD_TILL_CANCEL, one L.)
RESTING_POLL_S = 3        # seconds between status reads while
                          # a resting bid is live
RESTING_CANCEL_LEFT = 15  # cancel the resting bid's unfilled
                          # remainder when the window has this
                          # many seconds (or fewer) left

HERE = os.path.dirname(os.path.abspath(__file__))
_DEFAULT_STATE = os.path.join(HERE, "us_scout_premium_state.json")
if not os.path.exists(_DEFAULT_STATE):
    _DEFAULT_STATE = os.path.normpath(os.path.join(
        HERE, "..", "polymarket-us", "us_scout_v2_state.json"))
SCOUT_STATE = os.environ.get("PMUS_SCOUT_STATE", _DEFAULT_STATE)
# VET FEED (2026-11-29, Travell's order — "wire the vet to
# Polymarket; whatever paper bot is hot is the real bot"):
# a second signal source beside the premium scout. The
# vet_signal.py twin in this folder writes the vet's BTC
# 5-minute calls here in the premium record format; this
# executor fires them through the same path (first strike,
# caps, ladder, max-open). Signal keys are shared with the
# premium source, so a market both brains call is bought
# ONCE, never twice.
_DEFAULT_VET_STATE = os.path.join(HERE, "vet_state.json")
VET_STATE = os.environ.get("PMUS_VET_STATE", _DEFAULT_VET_STATE)
LOG = os.path.join(HERE, "pmus_executor_log.md")
STATE_F = os.path.join(HERE, "pmus_executor_state.json")
CONFIG_F = os.path.join(HERE, "pmus_config.txt")
STOP_F = os.path.join(HERE, "STOP.txt")
# ===== CT FOLLOWS US DAYLIGHT TIME (v3, Dec 2, 2026 — approved
# BEHAVIOR CHANGE) ====================================================
# CT used to be a FIXED UTC-6, which is wrong from the second Sunday
# of March to the first Sunday of November (CDT = UTC-5): day buckets,
# daily totals, the 3-losing-days pause and log times ran an hour
# off all summer. Now:
#   1. Python's zoneinfo "America/Chicago" (it uses the 'tzdata'
#      package automatically when that is installed — on Windows
#      install it once with:  py -m pip install tzdata);
#   2. if no time-zone database exists on this PC, a built-in US
#      daylight-time rule (CST UTC-6 / CDT UTC-5) — stdlib only, and
#      ONE plain log line says this fallback is in use;
#   3. if even that failed, the old fixed UTC-6 (logged too).
from datetime import tzinfo as _tzinfo


class _USCentralRule(_tzinfo):
    """US Central time from the US rule (2007+): CDT from 2:00 local
    on the second Sunday of March to 2:00 local on the first Sunday
    of November. Used only when no time-zone database exists."""

    @staticmethod
    def _nth_sunday(year, month, n):
        first = datetime(year, month, 1)
        return 1 + (6 - first.weekday()) % 7 + 7 * (n - 1)

    def _dst_local(self, dt):
        if dt is None:
            return False
        y = dt.year
        start = datetime(y, 3, self._nth_sunday(y, 3, 2), 2)
        end = datetime(y, 11, self._nth_sunday(y, 11, 1), 1)
        return start <= dt.replace(tzinfo=None) < end

    def utcoffset(self, dt):
        return timedelta(hours=-5 if self._dst_local(dt) else -6)

    def dst(self, dt):
        return timedelta(hours=1 if self._dst_local(dt) else 0)

    def tzname(self, dt):
        return "CDT" if self._dst_local(dt) else "CST"

    def fromutc(self, dt):
        u = dt.replace(tzinfo=None)
        y = u.year
        start = datetime(y, 3, self._nth_sunday(y, 3, 2), 8)   # 2:00 CST
        end = datetime(y, 11, self._nth_sunday(y, 11, 1), 7)   # 2:00 CDT
        off = -5 if start <= u < end else -6
        return (u + timedelta(hours=off)).replace(tzinfo=self)


def _make_ct():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Chicago"), "zoneinfo", None
    except Exception:
        pass
    try:
        rule = _USCentralRule()
        datetime.now(timezone.utc).astimezone(rule)
        return rule, "built-in US rule", (
            "NOTE — this PC has no time-zone database (the 'tzdata' "
            "package), so CT uses the built-in US daylight-time rule "
            "(CST = UTC-6, CDT = UTC-5). To use the official tables "
            "instead run once:  py -m pip install tzdata")
    except Exception:
        return timezone(timedelta(hours=-6)), "fixed UTC-6", (
            "WARNING — no time-zone database and the built-in "
            "daylight rule failed, so CT is a fixed UTC-6 (one hour "
            "off from March to November). Fix: py -m pip install tzdata")


CT, CT_SOURCE, _CT_NOTE = _make_ct()
_CT_NOTE_DONE = {"done": False}


def _ct_note_once():
    """Writes the time-zone fallback note into the log once."""
    if _CT_NOTE and not _CT_NOTE_DONE["done"]:
        _CT_NOTE_DONE["done"] = True
        log_line(_CT_NOTE)
# ===== end CT block ==================================================


# ===== MIOS HARDENING (Dec 2, 2026 review) — stdlib only ==========
# Nothing in this block places, sizes, prices or cancels an order.
# It only:
#   * writes the log as UTF-8 and never lets a log-file problem
#     crash the executor;
#   * writes pmus_executor_status.json (open positions, today's
#     P&L from this executor's own book, a heartbeat time) every
#     few seconds — also while a resting bid is being babysat —
#     for the supervisor (set its status_file to this name);
#   * warns in plain words when vet_state.json stops updating
#     (vet_signal.py died or froze = no new calls, silently);
#   * keeps the exchange's own fill report next to each booked
#     position ("fill_report") and logs a FILL TRUTH line, so the
#     real fill can be checked against the limit we sent;
#   * warns when the gateway's price fields come back in a shape
#     this file cannot read (FILL FIX and EXITS would be blind);
#   * trims seen-signal keys older than 7 days that no feed lists
#     any more (the lists only ever grew; every key still listed
#     by a feed is kept, so nothing can ever fire twice).
STATUS_F = os.path.join(HERE, "pmus_executor_status.json")
STATUS_EVERY_S = 5.0
FEED_STALE_S = 120          # GUESS, not from the pack: vet_signal
                            # saves every ~3s, so 2 minutes of
                            # silence means it is down or frozen.
SEEN_KEEP_DAYS = 7
# v3 — APPROVED BEHAVIOR CHANGE (Travell, Dec 2, 2026). ON by
# default. A gateway price that arrives as {"value": "0.55", ...}
# (the shape vet_signal.py's money() already accepts) is read
# instead of being treated as "no price", so the FILL FIX and the
# EXITS (take profit / stop loss) keep working in that case. Plain
# number prices are read exactly as before. Set False to go back to
# treating object-shaped prices as "no price".
BBO_ACCEPT_VALUE_OBJECTS = True
# ===== v4 (Dec 3, 2026 — MIOS optimization order, items 3 + 6) =====
# BOOKKEEPING / VISIBILITY ONLY — entries, caps, the ladder, lanes,
# exits and every number above are unchanged from the live bailout
# build (md5 4b2013449e...).
#   * status file: buying power under BOTH last_buying_power and
#     balance, plus ladder_step, balance_ts and balance_age_s, from
#     the freshest read (the main loop's ~12 s pre-stage or any
#     order-time check).
#   * --reconcile [--preview]: closes open rows whose window is over
#     with Polymarket US's official settlement (public read, no key),
#     or names them when the exchange has no result. Run it with the
#     executor STOPPED.
RECONCILE_GRACE_S = 120   # GUESS, not from the pack
# v3 — approved: when the retired premium scout's state file is
# missing, start on vet_state.json alone instead of refusing to
# start (the scout file is still read if it appears later; its
# existing entries are then marked seen, never backfilled).
_STATUS_CTX = {"st": None, "mode": None, "ts": 0.0}
_NOTE_LAST = {}
_LOG_FILE_WARNED = {"done": False}
_FEED_WATCH = {"missing_since": None}
_PRUNE_LAST = {"ts": 0.0}
_FILL_REPORTS = {}
_SCOUT_BASELINE = {"needed": False}


def _safe_print(text):
    """print() that cannot crash on a console/pipe code page."""
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        print(text.encode(enc, "replace").decode(enc, "replace"),
              flush=True)
    except Exception:
        pass


def _note_once_per(key, every_s, msg):
    now = time.time()
    if now - _NOTE_LAST.get(key, 0.0) >= every_s:
        _NOTE_LAST[key] = now
        log_line(msg)


def _write_json_atomic(path, obj, tries=3, pause=0.1):
    """Temp file + swap, retried while Windows holds a lock.
    Never raises; True when saved."""
    tmp = "%s.%d.tmp" % (path, os.getpid())
    for _ in range(max(1, tries)):
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f)
            os.replace(tmp, path)
            return True
        except OSError:
            time.sleep(pause)
        except (TypeError, ValueError):
            break
    try:
        os.remove(tmp)
    except OSError:
        pass
    return False


def status_tick(note="running", force=False):
    """Heartbeat for the supervisor. pnl_today is this executor's
    own LIVE book for today (real fills, modeled fees); in DRY mode
    it is null and the pretend number sits under dry_pnl_today."""
    st = _STATUS_CTX["st"]
    if st is None:
        return
    now = time.time()
    if not force and now - _STATUS_CTX["ts"] < STATUS_EVERY_S:
        return
    _STATUS_CTX["ts"] = now
    try:
        day_pnl = st.get("days", {}).get(today_ct())
        live = _STATUS_CTX["mode"] == "LIVE"
        # v4 item 3: freshest buying power — the pre-stage read
        # (refreshed ~12 s by the main loop) or the last order-time
        # check cached in st["last_bp"].
        bp = st.get("last_bp")
        bp_ts = st.get("last_bp_ts")
        if _BP_STAGE.get("balance") is not None and \
                _BP_STAGE.get("ts", 0) >= (bp_ts or 0):
            bp = _BP_STAGE["balance"]
            bp_ts = _BP_STAGE["ts"]
        if bp is not None:
            step = ladder_stake({"last_bp": bp})[0]
        else:
            step = None
        _write_json_atomic(STATUS_F, {
            "bot": "pmus_executor", "mode": _STATUS_CTX["mode"],
            "open_positions": len(st.get("open") or []),
            "pnl_today": (day_pnl if day_pnl is not None else 0.0)
            if live else None,
            "dry_pnl_today": None if live else day_pnl,
            "last_buying_power": bp,
            "balance": bp,
            "ladder_step": step,
            "balance_ts": int(bp_ts) if bp_ts else None,
            "balance_age_s": int(now - bp_ts) if bp_ts else None,
            "heartbeat_ts": int(now),
            "heartbeat_ct": now_ct().strftime("%Y-%m-%d %H:%M:%S CT"),
            "note": note})
    except Exception:
        pass


def feed_watch(vet):
    """Plain warning when vet_state.json goes quiet. Log only."""
    now = time.time()
    if vet is None:
        if _FEED_WATCH["missing_since"] is None:
            _FEED_WATCH["missing_since"] = now
        elif now - _FEED_WATCH["missing_since"] > FEED_STALE_S:
            _note_once_per("feed_missing", 600,
                           "VET FEED MISSING — I have not been able "
                           "to read %s for %d seconds. If "
                           "vet_signal.py is not running, NO new vet "
                           "or premium calls can reach this executor."
                           % (os.path.abspath(VET_STATE),
                              int(now - _FEED_WATCH["missing_since"])))
        return
    _FEED_WATCH["missing_since"] = None
    hb = vet.get("heartbeat")
    try:
        age = now - float(hb)
    except (TypeError, ValueError):
        return
    if age > FEED_STALE_S:
        _note_once_per("feed_stale", 600,
                       "VET FEED STALE — vet_state.json last updated "
                       "%d seconds ago. vet_signal.py has stopped or "
                       "frozen; no new calls will arrive until it is "
                       "restarted. (Open positions are unaffected.)"
                       % int(age))


def _key_wstart(k):
    try:
        return float(str(k).split(":", 2)[1])
    except (IndexError, ValueError):
        return None


def prune_seen(st, sources):
    """Hourly: drop seen keys older than SEEN_KEEP_DAYS that no
    feed lists any more. A key any feed still lists is always kept,
    and a key whose time cannot be read is always kept."""
    now = time.time()
    if now - _PRUNE_LAST["ts"] < 3600:
        return
    _PRUNE_LAST["ts"] = now
    listed = set()
    for src in sources:
        if not isinstance(src, dict):
            continue
        for rec in (src.get("positions") or []) + \
                (src.get("settled") or []):
            if isinstance(rec, dict):
                listed.add(signal_key(rec))
    cutoff = now - SEEN_KEEP_DAYS * 86400
    dropped = 0
    for name in ("seen_signals", "seen_settles", "acted_signals"):
        keys = st.get(name)
        if not isinstance(keys, list):
            continue
        keep = []
        for k in keys:
            ws = _key_wstart(k)
            if k in listed or ws is None or ws >= cutoff:
                keep.append(k)
        dropped += len(keys) - len(keep)
        st[name] = keep
    if dropped:
        log_line("HOUSEKEEPING — trimmed %d seen-signal keys older "
                 "than %d days that no feed lists any more."
                 % (dropped, SEEN_KEEP_DAYS))


def _trim(obj, depth=0):
    """Small, JSON-safe copy of an exchange answer for the record."""
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj if not isinstance(obj, str) else obj[:120]
    if depth >= 3:
        return None
    if isinstance(obj, dict):
        out = {}
        for k in list(obj)[:30]:
            out[str(k)] = _trim(obj[k], depth + 1)
        return out
    if isinstance(obj, (list, tuple)):
        return [_trim(x, depth + 1) for x in list(obj)[:10]]
    return str(obj)[:120]


def _remember_fill_report(order_id, executions=None, order=None):
    if not order_id:
        return
    rep = _FILL_REPORTS.setdefault(str(order_id), {})
    if executions is not None:
        rep["executions"] = _trim(executions)
    if order is not None:
        rep["order"] = _trim(order)
    while len(_FILL_REPORTS) > 50:
        _FILL_REPORTS.pop(next(iter(_FILL_REPORTS)))


def _reported_avg_px(rep):
    """Exchange-reported average price if the answer carried one.
    Field names are NOT verified against the SDK docs — when none
    is found this returns None and nothing is claimed."""
    def num(v):
        if isinstance(v, dict):
            v = v.get("value")
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    shares = cost = 0.0
    for e in rep.get("executions") or []:
        if not isinstance(e, dict):
            continue
        q, p = num(e.get("lastShares")), num(e.get("lastPx"))
        if q and p is not None:
            shares += q
            cost += q * p
    if shares > 0:
        return round(cost / shares, 4)
    order = rep.get("order") or {}
    for k in ("avgPx", "averagePx", "avgFillPx", "avgPrice"):
        v = num(order.get(k))
        if v is not None:
            return v
    return None


def _bbo_shape_check(md):
    """Warn (log only) when price fields arrive as objects that
    _bbo_money cannot read with BBO_ACCEPT_VALUE_OBJECTS off."""
    if BBO_ACCEPT_VALUE_OBJECTS:
        for k in ("bestBid", "bestAsk", "currentPx", "shortQuote"):
            if isinstance(md.get(k), dict):
                _note_once_per("bbo_shape_on", 21600,
                               "BBO NOTE — the gateway sends %s as an "
                               "object (%s); reading its \"value\" "
                               "because BBO_ACCEPT_VALUE_OBJECTS is on."
                               % (k, str(md.get(k))[:80]))
                return
        return
    for k in ("bestBid", "bestAsk", "currentPx", "shortQuote"):
        if isinstance(md.get(k), dict):
            _note_once_per("bbo_shape", 600,
                           "BBO FORMAT WARNING — the gateway sent %s "
                           "as an object (%s), which this file reads "
                           "as NO PRICE. While this shows, the FILL "
                           "FIX falls back to the scout price and the "
                           "EXITS (take profit / stop loss) cannot see "
                           "a bid. Show this line to Orion. "
                           "(Switch: BBO_ACCEPT_VALUE_OBJECTS.)"
                           % (k, str(md.get(k))[:80]))
            return


# ============================ HELPERS ===============================

def now_ct():
    return datetime.now(timezone.utc).astimezone(CT)


def today_ct():
    return now_ct().strftime("%Y-%m-%d")


def log_line(text):
    _ct_note_once()
    ts = now_ct().strftime("%Y-%m-%d %H:%M:%S CT")
    try:
        _log_write(ts, text)
    except Exception as exc:
        if not _LOG_FILE_WARNED["done"]:
            _LOG_FILE_WARNED["done"] = True
            _safe_print("WARNING — I could not write to %s (%s). "
                        "Lines still show here in the window."
                        % (LOG, exc))
    _safe_print(text)


def _log_write(ts, text):
    if not os.path.exists(LOG):
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("# POLYMARKET US EXECUTOR (LIVE-CAPABLE) — log\n\n"
                    "Micro limits: $%.2f stake, %s only, max %d "
                    "open, NO daily loss stop (Travell's standing "
                    "order). MODE in pmus_config.txt decides "
                    "whether orders are real: DRY = written down "
                    "only, no network, no money; LIVE = real "
                    "orders on Polymarket US.\n\n"
                    % (STAKE_USD, ", ".join(LANES), MAX_OPEN))
    with open(LOG, "a", encoding="utf-8", errors="replace") as f:
        f.write("- %s — %s\n" % (ts, text))


def load_state():
    if os.path.exists(STATE_F):
        try:
            with open(STATE_F) as f:
                return json.load(f)
        except Exception as exc:
            print("PROBLEM: pmus_executor_state.json exists but I "
                  "could not read it (%s). Check the file at %s — "
                  "if it is corrupted, move it aside and I will "
                  "start a fresh one." % (exc, STATE_F), flush=True)
            raise SystemExit(1)
    return {"open": [], "seen_signals": [], "seen_settles": [],
            "acted_signals": [], "days": {},
            "totals": {"orders": 0, "closed": 0, "wins": 0,
                       "losses": 0, "net": 0.0}}


def save_state(st):
    tmp = STATE_F + ".tmp"
    # WINDOWS SAVE FIX (Dec 2, 2026 — the same crash that
    # kept killing vet_signal, caught on camera in this
    # executor too): on Windows, os.replace refuses to
    # overwrite a file another program has open, and this
    # state file gets read by other windows — one refused
    # save used to kill the executor outright. The save now
    # retries for a few seconds (the lock lasts a moment),
    # and if the file stays locked it warns in plain words
    # and SKIPS the save instead of crashing. State is
    # re-saved every cycle, so the next save catches up.
    for attempt in range(10):
        try:
            with open(tmp, "w") as f:
                json.dump(st, f, indent=1)
            os.replace(tmp, STATE_F)
            return
        except OSError:
            if attempt == 9:
                print("WARNING — I could not save the "
                      "executor state file (another program "
                      "is holding it). Skipping this save — "
                      "the executor keeps running and the "
                      "next save will catch up.", flush=True)
                return
            time.sleep(0.3)


def ladder_stake(st):
    """BUILD-UP STAKE (2026-11-26, Travell's order): the
    stake is set by the account's buying power, cached in
    st["last_bp"] by every balance check (startup, group
    guard, per-order guard). No cached read yet -> the $1
    step: when the balance is unknown, buy smallest. Returns
    (stake, why); the why is logged so a photo of the window
    explains the size."""
    bp = st.get("last_bp")
    if bp is None:
        return 1.00, "buying power not read yet - $1 step"
    if bp >= 400.00:
        stake = round(0.03 * bp, 2)
        return stake, ("buying power $%.2f -> 3%% step $%.2f"
                       % (bp, stake))
    for floor_bp, stake in LADDER:
        if bp >= floor_bp:
            return stake, ("buying power $%.2f -> $%.2f step"
                           % (bp, stake))
    return 1.00, "buying power $%.2f -> $1 step" % bp


def kill_switch_on():
    """STOP.txt in this folder = no new orders, in any mode."""
    return os.path.exists(STOP_F)


def signal_key(pos):
    """One scout signal = one key: coin + window start + market."""
    return "%s:%s:%s" % (pos.get("coin"), pos.get("wstart"),
                         pos.get("market_slug"))


def fee_estimate(contracts, side_price):
    """Taker fee model: Theta x C x p x (1 - p), Theta = 0.095.
    p x (1 - p) is the same from either side of the book, so the
    side's own price is fine here."""
    return round(FEE_COEF * contracts * side_price
                 * (1.0 - side_price), 4)


def fee_within_max_win(contracts, side_price):
    """Fee guard (NOTIONAL ANCHOR variant): the modeled taker
    fee may never exceed half the trade's max win. Fee and max
    win both scale with contracts, so this is really a price
    check — fee / max-win = FEE_COEF x p, at most 8.1% at the
    85c ceiling. It never binds with today's fee and caps; it
    exists so a future fee or cap change fails closed instead
    of silently overpaying."""
    max_win = contracts * (1.0 - side_price)
    if max_win <= 0:
        return False
    return fee_estimate(contracts, side_price) <= 0.5 * max_win


def micro_resize(client, prep, avail):
    """MICRO SIZING (2026-11-30, Travell's order — the
    Kalshi micro tune of the same day, mirrored): shrink
    one prepared order to what a micro buying power can
    actually carry. Called ONLY from the two LIVE balance
    guards (execute_prepared, handle_signal_group) when
    the buying power is under MICRO_BP_USD, with prep
    already at its final (repriced, snapped, tier-capped)
    price:
      * contracts = floor(avail / price) — the +1e-9 is a
        float-dust guard only (0.18 / 0.09 must come out 2,
        not 1); it can overshoot true affordability by at
        most a billionth of a dollar.
      * The fit runs on COST ALONE, exactly as on Kalshi:
        the modeled fee is computed and logged in the
        MICRO SIZING line, never fitted — at $0.18 any
        fee-inclusive fit blocks every seat.
      * The market's own minimumTradeQty is still
        honored: if the micro size is under it but the
        minimum itself fits the balance, the size rises
        to the minimum; if the minimum does not fit, the
        pick skips — the venue would reject less.
      * avail under one contract's price -> the pick
        skips with the plain line below (the Kalshi
        executor's wording, mirrored).
    Mutates prep["contracts"] / prep["cost"] in place, so
    the size flows through first strike, the resting bid
    and the heat loop alike. Returns True when the order
    may proceed at the micro size."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["limit_price"]
    n = int(math.floor(avail / price + 1e-9)) \
        if price > 0 else 0
    if n < 1:
        log_line("SKIP %s %s %s — $%.2f free in the account "
                 "cannot cover even one contract @ %sc "
                 "(insufficient for one contract). No order."
                 % (coin, slug, side, avail,
                    fmt_cents(price)))
        return False
    min_qty, _tick = fetch_market_rules(client, slug)
    if min_qty is not None and n < min_qty:
        if min_qty * price <= avail:
            log_line("NOTE %s %s %s — micro size %d is "
                     "under this market's minimum trade "
                     "quantity %s, and the minimum fits the "
                     "$%.2f buying power, so the size rises "
                     "to the minimum (cost $%.2f)."
                     % (coin, slug, side, n, min_qty, avail,
                        round(min_qty * price, 4)))
            n = int(min_qty)
        else:
            log_line("SKIP %s %s %s — this market's "
                     "minimum trade is %s contracts "
                     "($%.2f), which is over the $%.2f "
                     "buying power. No order."
                     % (coin, slug, side, min_qty,
                        round(min_qty * price, 4), avail))
            return False
    if n != prep["contracts"]:
        prep["contracts"] = n
        prep["cost"] = round(n * price, 4)
        log_line("MICRO SIZING %s %s %s — buying power "
                 "$%.2f is under the $%.2f ladder step, so "
                 "this order sizes down to what the balance "
                 "covers: %d contract(s) @ %sc, cost $%.2f. "
                 "Modeled fee ~$%.2f is computed and "
                 "reported but NOT fitted — the micro fit "
                 "runs on cost alone, same as the Kalshi "
                 "build."
                 % (coin, slug, side, avail, MICRO_BP_USD,
                    n, fmt_cents(price), prep["cost"],
                    fee_estimate(n, price)))
    return True


# ====================== CONFIG + LIVE SETUP =========================
# Everything in this section runs ONLY when MODE == "LIVE".
# In DRY mode the SDK is never imported, no secret is read, and
# no network request can happen.

def load_config():
    """Read pmus_config.txt. Returns a dict (possibly empty).
    A missing config file is NOT an error by itself: it means
    MODE defaults to DRY and no live order is possible."""
    cfg = {}
    if not os.path.exists(CONFIG_F):
        return cfg
    with open(CONFIG_F) as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            cfg[k.strip().upper()] = v.strip()
    return cfg


def load_live_client(cfg):
    """Build the official SDK client from the config + secret
    file. Any problem prints exactly what is missing and where
    it should be, then exits — a live executor with a
    half-working key setup must not run."""
    try:
        from polymarket_us import PolymarketUS
    except ImportError:
        print("PROBLEM: the official 'polymarket-us' package is "
              "not installed, and LIVE mode needs it (it does "
              "the signing).\n"
              "  Fix: open a command prompt in this folder and "
              "run:\n"
              "      pip install polymarket-us\n"
              "  Then start this executor again.", flush=True)
        raise SystemExit(1)
    key_id = cfg.get("KEY_ID", "")
    secret_name = cfg.get("SECRET_FILE", "")
    if not key_id or "PASTE" in key_id.upper() \
            or "YOUR" in key_id.upper():
        print("PROBLEM: pmus_config.txt does not have a real "
              "KEY_ID yet.\n"
              "  File: %s\n"
              "  The KEY_ID line must hold the Key ID from "
              "polymarket.us/developer (it looks like a UUID). "
              "Fill it in WITH Orion, then start again."
              % CONFIG_F, flush=True)
        raise SystemExit(1)
    if not secret_name:
        print("PROBLEM: pmus_config.txt is missing its "
              "SECRET_FILE line.\n"
              "  It should read: SECRET_FILE=PMUSSecret.txt\n"
              "  File: %s" % CONFIG_F, flush=True)
        raise SystemExit(1)
    secret_path = os.path.join(HERE, secret_name)
    if not os.path.exists(secret_path):
        print("PROBLEM: the secret file named in "
              "pmus_config.txt is not in this folder.\n"
              "  Looked for: %s\n"
              "  What to check: SECRET_FILE must be the exact "
              "name of the file holding the Secret Key from "
              "polymarket.us/developer, and that file must be "
              "in this folder: %s\n"
              "  The secret is shown when the key is created — "
              "never type it into a chat, never send it to "
              "anybody." % (secret_path, HERE), flush=True)
        raise SystemExit(1)
    with open(secret_path) as f:
        secret = f.read().strip()
    try:
        raw = base64.b64decode(secret, validate=True)
        if len(raw) not in (32, 64):
            raise ValueError("decoded to %d bytes" % len(raw))
    except Exception as exc:
        print("PROBLEM: I found the secret file but its contents "
              "do not decode as a Polymarket US secret (%s).\n"
              "  File: %s\n"
              "  What to check: the file must contain ONLY the "
              "Secret Key text from polymarket.us/developer, "
              "exactly as shown when the key was created — no "
              "extra words, no 'SECRET=' in front of it."
              % (exc, secret_path), flush=True)
        raise SystemExit(1)
    return PolymarketUS(key_id=key_id, secret_key=secret)


def get_buying_power(client):
    """GET /v1/account/balances via the SDK. Returns
    (dollars_float, None) on success or (None, problem) where
    problem is a plain-English string."""
    try:
        resp = client.account.balances()
    except Exception as exc:
        return None, ("the balance check failed (%s). Check the "
                      "internet connection on this PC; a 401 in "
                      "that message means the Key ID or secret "
                      "file is wrong." % str(exc)[:300])
    balances = resp.get("balances") if isinstance(resp, dict) \
        else None
    if not balances:
        return None, ("Polymarket US answered the balance check "
                      "with no balances list: %s — tell Orion "
                      "the exact text." % str(resp)[:300])
    chosen = None
    for b in balances:
        if isinstance(b, dict) and b.get("currency") == "USD":
            chosen = b
            break
    if chosen is None:
        chosen = balances[0]
    bp = chosen.get("buyingPower") if isinstance(chosen, dict) \
        else None
    if bp is None:
        return None, ("the balance answer had no buyingPower "
                      "field: %s — tell Orion the exact text."
                      % str(chosen)[:300])
    try:
        return float(bp), None
    except (TypeError, ValueError):
        return None, ("the buyingPower value (%r) was not a "
                      "number — tell Orion." % (bp,))



# ================= PRE-STAGING (SPEED) ======================
# PRE-STAGE BUILD (2026-11-28, Travell's order): the buying-
# power read used to happen AT signal time — once per single
# pick, once per group — in the same burst as every other
# check. Now the main loop keeps a staged read warm (it
# re-reads buying power whenever the stage is older than
# PRESTAGE_REFRESH_S) and the order path spends the staged
# value when it is fresh (<= PRESTAGE_TTL_S old). A stale or
# missing stage falls back to the exact at-order read this
# file has always done, and a FAILED read is never staged —
# the balance guard still fails closed. book_fill clears
# the stage, so the first order after any fill always
# re-reads: a fill really moved the money.

PRESTAGE_TTL_S = 20.0      # staged buying power usable this long
PRESTAGE_REFRESH_S = 12.0  # main loop re-stages past this age

_BP_STAGE = {"ts": 0.0, "balance": None}


def prestage_buying_power(client):
    """Read buying power NOW and stage it. Returns the same
    (balance, problem) pair get_buying_power returns; only a
    successful read is staged."""
    balance, problem = get_buying_power(client)
    if problem is None:
        _BP_STAGE["balance"] = balance
        _BP_STAGE["ts"] = time.time()
    return balance, problem


def buying_power_fast(client):
    """(balance, problem) for the order path: the staged
    read when fresh, otherwise a live read (which re-stages
    itself when it lands)."""
    if _BP_STAGE["balance"] is not None and \
            time.time() - _BP_STAGE["ts"] <= PRESTAGE_TTL_S:
        return _BP_STAGE["balance"], None
    return prestage_buying_power(client)


def _bp_stage_invalidate():
    _BP_STAGE["ts"] = 0.0
    _BP_STAGE["balance"] = None


PMUS_GATEWAY = "https://gateway.polymarket.us"


def _bbo_money(v):
    if isinstance(v, dict) and BBO_ACCEPT_VALUE_OBJECTS:
        v = v.get("value")
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def fetch_live_ask(market_slug, side):
    """FILL FIX (2026-11-28, Travell's order): the LIVE ask
    for one side, read from the same public gateway BBO
    endpoint the scout prices off (GET /v1/markets/{slug}/bbo
    — no key involved). Up ask = bestAsk (fallback
    currentPx); Down ask = shortQuote (fallback 1 - bestBid,
    then 1 - currentPx) — the scout's exact field math.
    Returns a float in (0, 1), or None when the book cannot
    be read; None always means 'fall back to the anchored
    behavior', never a guess."""
    url = "%s/v1/markets/%s/bbo" % (PMUS_GATEWAY, market_slug)
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "pmus-executor"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            d = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    md = d.get("marketData")
    if not isinstance(md, dict):
        return None
    _bbo_shape_check(md)
    cur = _bbo_money(md.get("currentPx"))
    bid = _bbo_money(md.get("bestBid"))
    ask = _bbo_money(md.get("bestAsk"))
    short_q = _bbo_money(md.get("shortQuote"))
    if side == "Up":
        out = ask if ask is not None else cur
    else:
        out = short_q
        if out is None and bid is not None:
            out = round(1.0 - bid, 4)
        if out is None and cur is not None:
            out = round(1.0 - cur, 4)
    if out is None or out <= 0 or out >= 1:
        return None
    return out


def fetch_live_bid(market_slug, side):
    """TP97 (2026-12-02): the LIVE bid (and mid) for the side
    we HOLD, read from the same public gateway BBO endpoint
    as fetch_live_ask. Up bid = bestBid; Down bid =
    1 - bestAsk (the YES ask is the quote a NO holder
    effectively sells into); Down ask = 1 - bestBid. Mid is
    (bid + ask) / 2 on our side when both quotes exist.
    Returns (bid, mid), or (None, None) when the book cannot
    be read — None always means 'no kill decision this
    pass', never a guess."""
    url = "%s/v1/markets/%s/bbo" % (PMUS_GATEWAY, market_slug)
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "pmus-executor"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            d = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None, None
    if not isinstance(d, dict):
        return None, None
    md = d.get("marketData")
    if not isinstance(md, dict):
        return None, None
    _bbo_shape_check(md)
    cur = _bbo_money(md.get("currentPx"))
    ybid = _bbo_money(md.get("bestBid"))
    yask = _bbo_money(md.get("bestAsk"))
    if ybid is None:
        ybid = cur
    if yask is None:
        yask = cur
    if side == "Up":
        bid, ask = ybid, yask
    else:
        bid = round(1.0 - yask, 4) if yask is not None else None
        ask = round(1.0 - ybid, 4) if ybid is not None else None
    if bid is None or bid <= 0 or bid >= 1:
        return None, None
    mid = round((bid + ask) / 2.0, 4) if ask is not None \
        else bid
    return bid, mid


def _exit_sell_yes_price(client, slug, side, bid, slip=0.0):
    """The YES-side limit price for an exit sell (price.value
    is always the YES price on this venue). Snapped to the
    market's tick TOWARD marketable — a YES sell snaps down,
    a NO sell's YES price snaps up — so a half-cent bid is
    not rejected as off-tick. Falls back to the raw price
    when the tick cannot be read; a rejection then just
    retries on the next pass."""
    yes = bid - slip if side == "Up" else round(1.0 - bid + slip, 4)
    tick = None
    try:
        _minq, tick = fetch_market_rules(client, slug)
    except Exception:
        tick = None
    if tick and tick > 0:
        steps = yes / tick
        if side == "Up":
            yes = math.floor(steps + 1e-9) * tick
        else:
            yes = math.ceil(steps - 1e-9) * tick
        yes = round(yes, 4)
    return min(max(yes, 0.01), 0.99)


_EXIT_LAST = {}


def _exit_lines(pos):
    """(entry, tp_target, stop_line) for one position, from
    its average entry price (cost / contracts — cost is
    contracts x entry, the fee rides separately). The pair
    mirrors the Kalshi executor exactly: TAKE PROFIT at
    double the entry, capped at EXIT_TP_CAP (the kill gate,
    90c); STOP LOSS at two-thirds of the entry, floored to
    the cent. (None, None, None) when the entry cannot be
    known (ghost/legacy rows) — no lines, no exit; the
    settle path owns those."""
    contracts = int(pos.get("contracts") or 0)
    cost = pos.get("cost")
    if contracts < 1 or not cost:
        return None, None, None
    entry = cost / float(contracts)
    if entry <= 0 or entry >= 1:
        return None, None, None
    tp = min(2.0 * entry, EXIT_TP_CAP)
    stop = math.floor(entry * 100.0 * 2.0 / 3.0) / 100.0
    return round(entry, 4), round(tp, 4), round(stop, 4)


def _exits_one(st, client, pos, now):
    """One position through the exit pair. See exits_watch
    for the rules; this helper may raise — the caller
    catches per position so one bad read never stops the
    watch or the main loop."""
    if RIDE_OUT:
        # RIDE OUT (2026-12-03): no take profit, no stop
        # loss, no bailout — the position rides to
        # settlement, exactly like the paper book.
        return
    if pos.get("tp97_unclear") or pos.get("exit_unclear"):
        return
    wend = pos.get("wend")
    if wend and now > wend:
        return
    key = pos.get("idem") or pos.get("market_slug")
    if now - _EXIT_LAST.get(key, 0) < EXIT_POLL_S:
        return
    _EXIT_LAST[key] = now
    entry, tp_target, stop_line = _exit_lines(pos)
    if tp_target is None:
        return
    bid, mid = fetch_live_bid(pos["market_slug"], pos["side"])
    # v5 SMART TAKE-PROFIT: looks at this same read (SHADOW logs only).
    # In LIVE it sells only when no frozen exit fires on this read.
    if stp_pmus_check(st, client, pos, bid, mid, entry, tp_target,
                      stop_line, now):
        return
    if bid is None:
        return
    if bid >= tp_target or (mid >= tp_target and bid
                            >= tp_target - EXIT_MID_ASSIST):
        why = "TAKE PROFIT"
    elif bid <= stop_line:
        why = "STOP LOSS"
    elif (wend and 0 < wend - now <= BAILOUT_SECONDS_LEFT
          and bid < entry):
        why = "BAILOUT"
    else:
        return
    contracts = int(pos["contracts"])
    if contracts < 1:
        return
    intent = "ORDER_INTENT_SELL_LONG" if pos["side"] == "Up" \
        else "ORDER_INTENT_SELL_SHORT"
    slip = EXIT_SLIP if why in ("STOP LOSS", "BAILOUT") else 0.0
    yes_price = _exit_sell_yes_price(client, pos["market_slug"],
                                     pos["side"], bid, slip)
    side_price = yes_price if pos["side"] == "Up" \
        else round(1.0 - yes_price, 4)
    idem = (pos.get("idem") or "pos") \
        + ("-extp" if why == "TAKE PROFIT"
           else "-exsl" if why == "STOP LOSS" else "-exbl")
    if slip:
        log_line("EXIT SLIP %s %s -- this %s sell is priced "
                 "%sc under the bid (at %sc) so it lands; "
                 "priced at the bid it kept filling NOTHING."
                 % (pos["coin"], pos["side"], why,
                    fmt_cents(slip), fmt_cents(side_price)))
    if why == "TAKE PROFIT":
        log_line("TAKE PROFIT %s %s — entry %sc, the bid "
                 "hit %sc (mid %sc; target %sc = double "
                 "the entry, capped at 90c). Selling ALL "
                 "%d contracts at %sc NOW — banked, not "
                 "ridden into the settlement flip."
                 % (pos["coin"], pos["side"],
                    fmt_cents(entry), fmt_cents(bid),
                    fmt_cents(mid), fmt_cents(tp_target),
                    contracts, fmt_cents(side_price)))
    elif why == "STOP LOSS":
        log_line("STOP LOSS %s %s — entry %sc, the bid "
                 "fell to %sc (line %sc = two-thirds of "
                 "the entry). Selling ALL %d contracts "
                 "at %sc NOW instead of riding it to zero."
                 % (pos["coin"], pos["side"],
                    fmt_cents(entry), fmt_cents(bid),
                    fmt_cents(stop_line), contracts,
                    fmt_cents(side_price)))
    else:
        log_line("BAILOUT %s %s — entry %sc, the bid is "
                 "%sc with %.0f seconds left in the window. "
                 "Selling ALL %d contracts at %sc NOW — an "
                 "under-water position this late almost "
                 "never comes back; bank what is left "
                 "instead of riding it to zero."
                 % (pos["coin"], pos["side"],
                    fmt_cents(entry), fmt_cents(bid),
                    wend - now, contracts,
                    fmt_cents(side_price)))
    ok, info = place_order_live(client, pos["market_slug"],
                                intent, yes_price, contracts,
                                idem)
    if not ok:
        if str(info).startswith(ORDER_UNCLEAR_TAG):
            pos["exit_unclear"] = True
            save_state(st)
            log_line("%s sell UNCLEAR %s %s — %s The sell "
                     "may have landed, so it is NOT re-sent "
                     "blind — check the Polymarket US app; "
                     "if it did not land, the position "
                     "still settles the normal way."
                     % (why, pos["coin"], pos["side"], info))
            return
        log_line("%s sell FAILED %s %s — %s The position "
                 "stays open and the next pass retries."
                 % (why, pos["coin"], pos["side"], info))
        return
    filled = info["filled"]
    if filled is None:
        pos["exit_unclear"] = True
        save_state(st)
        log_line("%s sell SENT %s %s (Polymarket US order "
                 "%s), but the answer did not say how many "
                 "contracts filled. NOT re-selling blind — "
                 "check the Polymarket US app for this order; "
                 "if the sell did not land, the position still "
                 "settles the normal way."
                 % (why, pos["coin"], pos["side"],
                    info["order_id"]))
        return
    filled = int(filled)
    if filled <= 0:
        log_line("%s sell filled NOTHING %s %s — the book "
                 "moved away between the read and the order. "
                 "The position stays open; the next pass "
                 "retries at the new bid."
                 % (why, pos["coin"], pos["side"]))
        return
    total = contracts
    frac = filled / float(total)
    cost_part = round(pos["cost"] * frac, 4)
    fee_part = round(pos.get("fee", 0.0) * frac, 4)
    proceeds = round(filled * side_price, 4)
    sell_fee = fee_estimate(filled, side_price)
    pnl = round(proceeds - sell_fee - cost_part - fee_part, 2)
    day = today_ct()
    st["days"][day] = round(st["days"].get(day, 0.0) + pnl, 2)
    st["totals"]["net"] = round(st["totals"]["net"] + pnl, 2)
    if filled >= total:
        st["open"].remove(pos)
        st["totals"]["closed"] += 1
        st["totals"]["wins" if pnl >= 0 else "losses"] += 1
        log_line("%s CLOSED %s %s — sold all %d contracts "
                 "at %sc, proceeds $%.2f, modeled sell fee "
                 "$%.2f, P&L %+.2f (banked by the exit, not "
                 "settled) | totals: %d closed, net %+.2f | "
                 "today (%s): %+.2f"
                 % (why, pos["coin"], pos["side"], filled,
                    fmt_cents(side_price), proceeds, sell_fee,
                    pnl, st["totals"]["closed"],
                    st["totals"]["net"], day, st["days"][day]))
    else:
        pos["contracts"] = total - filled
        pos["cost"] = round(pos["cost"] - cost_part, 4)
        pos["fee"] = round(pos.get("fee", 0.0) - fee_part, 4)
        log_line("%s PARTIAL %s %s — sold %d of %d "
                 "contracts at %sc, P&L %+.2f banked; %d "
                 "contracts stay open and stay under the "
                 "exits."
                 % (why, pos["coin"], pos["side"], filled,
                    total, fmt_cents(side_price), pnl,
                    pos["contracts"]))
    save_state(st)


def exits_watch(st, client):
    """EXIT PAIR (2026-12-02 evening, Travell's order —
    built after he watched a winner peak under the old 97c
    gate and ride to zero: 'this is what the whole damn
    thing was about, to take the emotion out of it'): every
    main-loop pass, each open position's live bid is
    checked (at most once per EXIT_POLL_S per position)
    against the SAME exit pair the Kalshi executor runs —
    TAKE PROFIT at double the entry, capped at 90c (bid at
    the target, or mid at the target with the bid within a
    cent under it), and STOP LOSS at two-thirds of the
    entry. Either trigger sells the WHOLE position at the
    bid with an immediate-or-cancel limit sell using the
    venue's verified sell intents (ORDER_INTENT_SELL_LONG
    for Up, ORDER_INTENT_SELL_SHORT for Down; price.value
    is always the YES-side price). Before this build the
    executor's only sell rule was the 97c kill gate (the
    morning's TP97 build): no stop at all, and a winner
    that peaked at 90-96c still rode to settlement and
    took the coin flip. Now the position is protected on
    the way up AND on the way down. Fail-safe by
    construction: an unreadable book, a failed order, or a
    zero fill leaves the position open for the next pass;
    an unclear fill answer marks the position and never
    re-sells blind. Positions past their window end are
    skipped — their market is gone and the settle path
    owns them. Nothing here is allowed to raise into the
    main loop."""
    now = time.time()
    _STP_CTX.update(st=st, client=client)   # v5: for the resting hook
    for pos in list(st["open"]):
        try:
            _exits_one(st, client, pos, now)
        except Exception as exc:
            log_line("EXIT WATCH problem on %s %s (%s) — "
                     "the position is left open and the "
                     "watch retries next pass."
                     % (pos.get("coin"), pos.get("market_slug"),
                        exc))



# ===== SMART TAKE-PROFIT ENGINE stp-1 — SHARED SECTION =================
# Identical copy in kalshi_executor_live_v5.py, pmus_executor_live_v5.py,
# hedge_executor_live_v4.py and smart_tp.py (a test proves the copies
# match byte for byte). Pure: no network, no state, never places an
# order. Spec: SMART_TAKE_PROFIT_SPEC.md (Dec 3, 2026). Built for Travell.
# BEHAVIOR CHANGE (user-requested exit logic) — shipped "SHADOW":
#   "OFF"    : nothing computed.
#   "SHADOW" : (default) computed on every exit check, written to this
#              bot's smart_tp_shadow_<bot>.csv, log line on a change.
#              Places NOTHING. The frozen exits run first, unchanged.
#   "LIVE"   : may place sell-only IOC orders at the bid for contracts
#              the frozen exits have not sold, ONLY on a pass where no
#              frozen exit fires. Any other value = "OFF".
# Math, per contract: S (sell now) = bid - fee(bid); H (hold) =
# p_hat x $1.00; stake-lock count = ceil(cost / S). p_hat = the model
# fair value when the position carries one ("model"), otherwise the
# market mid ("mid"; the bid alone when there is no ask: "bid"). With
# a market p_hat the engine never claims an edge: only the stake-lock
# and end-of-window locks can fire. Every number below is a GUESS from
# the spec until checked on real plays.
import math as _stp_math
SMART_TP_MODE = "SHADOW"
STP_MARGIN = 0.01             # GUESS (spec): 1c per contract
STP_MAX_BID_AGE_S = 5.0       # GUESS (spec): older bid = NO SELL
STP_ZONE_A_MULT = 2.0         # GUESS (spec): zone A at bid >= 2x entry
STP_ZONE_B_SECS = 120         # GUESS (spec): zone B, 15-min: <= 120 s
STP_ZONE_B_BID = 0.85         # GUESS (spec): zone B bid >= 85c
STP_ZONE_C_SECS = 45          # GUESS (spec): zone C, 15-min: <= 45 s
STP_HEDGE_ZONE_C_SECS = 30    # GUESS (spec): zone C, hedge: <= 30 s
STP_HEDGE_LOCK_BID = 0.93     # GUESS (spec): hedge stake-lock bid
STP_HEDGE_LOCK_MIN_SECS = 10  # GUESS (spec): ... with more than 10 s left
STP_LOCK_INCLUDES_ENTRY_FEE = False  # GUESS: spec table uses cost = n x e
STP_CSV_COLS = ["time", "bot", "where", "key", "side", "secs_left",
                "entry", "held", "bid", "ask", "bid_age_s", "mult",
                "p_hat", "p_src", "S", "H", "lock_n", "zone", "verdict",
                "sell_n", "frozen_exit", "acted", "alt_if_mid", "reason"]


def stp_mode():
    m = SMART_TP_MODE
    return m if m in ("OFF", "SHADOW", "LIVE") else "OFF"


def stp_fee(coef, price):
    return coef * price * (1.0 - price)


def stp_lock_count(cost, bid, coef):
    """Contracts to sell at this bid to get `cost` back, or None."""
    s = bid - stp_fee(coef, bid)
    if s <= 0 or cost is None or cost <= 0:
        return None
    return int(_stp_math.ceil(cost / s - 1e-9))


def _stp_num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def stp_decide(profile, entry, held, bid, secs_left=None, ask=None,
               p_model=None, fee_coef=0.07, bid_age_s=0.0, locked=False,
               cost=None, _alt=True):
    """ONE decision for ONE position at ONE moment. profile "15m"
    (Kalshi 15-min, Polymarket US: zones A, B, C) or "hedge" (zone C
    per leg + the 93c stake-lock). Returns a dict with verdict SELL /
    HOLD / NO-SELL, sell_n (never more than held, never a fraction),
    zone, S, H, p_hat, p_src, lock_n and a plain reason."""
    entry, bid, ask = _stp_num(entry), _stp_num(bid), _stp_num(ask)
    secs, age, pm = _stp_num(secs_left), _stp_num(bid_age_s), \
        _stp_num(p_model)
    try:
        n = int(_stp_math.floor(float(held or 0) + 1e-9))
    except (TypeError, ValueError):
        n = 0
    out = {"verdict": "NO-SELL", "sell_n": 0, "zone": None, "S": None,
           "H": None, "p_hat": None, "p_src": None, "lock_n": None,
           "mult": None, "held": n, "secs_left": secs, "alt_if_mid": "",
           "reason": ""}
    if n < 1:
        out["reason"] = "nothing held"
        return out
    if entry is None or not 0 < entry < 1:
        out["reason"] = "entry price unknown"
        return out
    if bid is None or not 0 < bid < 1:
        out["reason"] = "no bid to sell into"
        return out
    if age is not None and age > STP_MAX_BID_AGE_S:
        out["reason"] = "bid is stale (%.1fs old > %.0fs)" % (
            age, STP_MAX_BID_AGE_S)
        return out
    S = bid - stp_fee(fee_coef, bid)
    if ask is not None and bid < ask < 1:
        mid, src = (bid + ask) / 2.0, "mid"
    else:
        mid, src = bid, "bid"
    model = pm is not None and 0 < pm < 1
    p_hat = pm if model else mid
    H = p_hat * 1.00
    if cost is None:
        cost = n * entry + (stp_fee(fee_coef, entry) * n
                            if STP_LOCK_INCLUDES_ENTRY_FEE else 0.0)
    lock = stp_lock_count(cost, bid, fee_coef)
    out.update(S=round(S, 4), H=round(H, 4), p_hat=round(p_hat, 4),
               p_src="model" if model else src, mult=round(bid / entry, 2),
               lock_n=None if lock is None else min(lock, n),
               verdict="HOLD")
    if model and _alt:
        a = stp_decide(profile, entry, n, bid, secs, ask, None, fee_coef,
                       age, locked, cost, _alt=False)
        out["alt_if_mid"] = "%s%s" % (a["verdict"], (" %d (%s)" % (
            a["sell_n"], a["zone"])) if a["verdict"] == "SELL" else "")

    def sell(k, zone, why):
        k = max(0, min(int(k), n))
        if k < 1:
            out["reason"] = why + " — but that rounds to 0 contracts"
            return out
        out.update(verdict="SELL", sell_n=k, zone=zone, reason=why)
        return out

    c_secs = STP_ZONE_C_SECS if profile == "15m" else STP_HEDGE_ZONE_C_SECS
    if secs is not None and 0 < secs <= c_secs:
        if bid > entry:
            return sell(n, "C", "end window: %.0fs left and the bid %.0fc "
                        "is above the %.0fc entry — lock the profit"
                        % (secs, bid * 100, entry * 100))
        out["reason"] = ("end window but the bid is not above entry — the "
                         "frozen bailout/stop owns this one")
        return out
    if profile == "hedge":
        if bid >= STP_HEDGE_LOCK_BID and secs is not None \
                and secs > STP_HEDGE_LOCK_MIN_SECS:
            if locked:
                out["reason"] = "stake already locked on this leg"
                return out
            return sell(lock if lock is not None else n, "LOCK93",
                        "bid %.0fc >= %.0fc with %.0fs left: sell %s to get "
                        "the stake back, the rest rides free"
                        % (bid * 100, STP_HEDGE_LOCK_BID * 100, secs,
                           lock))
        out["reason"] = "hedge legs ride to settlement outside zone C / 93c"
        return out
    if secs is not None and 0 < secs <= STP_ZONE_B_SECS \
            and bid >= STP_ZONE_B_BID:
        if model and p_hat >= bid + STP_MARGIN:
            out["zone"] = "B"
            out["reason"] = ("late and high, but the model's %.2f is above "
                             "the bid + margin: HOLD" % p_hat)
            return out
        return sell(n, "B", "late and high: %.0fs left, bid %.0fc >= %.0fc"
                    % (secs, bid * 100, STP_ZONE_B_BID * 100))
    if model and S >= H + STP_MARGIN:
        return sell(n, "EDGE-GONE", "selling now ($%.3f) beats the model's "
                    "hold value ($%.3f) by the margin" % (S, H))
    if model and H >= S + STP_MARGIN:
        out["zone"] = "HOLD-WIN"
        out["reason"] = ("the model says hold: H $%.3f >= S $%.3f + margin"
                         % (H, S))
        return out
    if bid >= STP_ZONE_A_MULT * entry:
        if locked:
            out["reason"] = "stake already locked; the rest rides"
            return out
        return sell(lock if lock is not None else n, "A",
                    "%.1fx the entry: sell %s to get the $%.2f stake back, "
                    "the rest rides free" % (bid / entry, lock, cost))
    out["reason"] = "no zone applies (%.2fx entry%s)" % (
        bid / entry, "" if secs is not None else ", time left unknown")
    return out


def stp_csv(path, row):
    """Append one row; never raises. True when written."""
    try:
        import csv as _stp_csv
        import os as _stp_os
        new = not _stp_os.path.exists(path)
        with open(path, "a", encoding="utf-8", newline="") as f:
            w = _stp_csv.writer(f)
            if new:
                w.writerow(STP_CSV_COLS)
            w.writerow([row.get(c, "") for c in STP_CSV_COLS])
        return True
    except Exception:
        return False


def stp_says(d):
    """Plain words for one decision: WOULD SELL k of n at b, because..."""
    if d["verdict"] == "SELL":
        head = "WOULD SELL %d of %d" % (d["sell_n"], d["held"])
    else:
        head = d["verdict"]
    nums = ""
    if d["S"] is not None:
        nums = (" | per contract: sell now $%.3f vs hold $%.3f (p_hat %.3f "
                "from %s); stake-lock = %s" % (d["S"], d["H"], d["p_hat"],
                                              d["p_src"], d["lock_n"]))
    return "%s%s — %s%s%s" % (head, (" [zone %s]" % d["zone"])
                              if d["zone"] else "", d["reason"], nums,
                              (" | with p_hat = mid it would: %s"
                               % d["alt_if_mid"]) if d["alt_if_mid"] else "")
_STP_SIM = {}
_STP_SEEN = {}


def stp_sim(key):
    """SHADOW bookkeeping (memory only): what the smart rule WOULD have
    sold so far on this position, so its next look starts from there."""
    return _STP_SIM.setdefault(key, {"sold": 0, "locked": False})


def stp_record(bot, csv_path, key, where, d, frozen, acted, extra,
               log_fn, now_text=""):
    """CSV row every look; a log line only when the verdict, zone or
    frozen-rule label changes (no spam). In SHADOW a SELL is booked only in the memory
    simulation. Never raises."""
    try:
        mode = stp_mode()
        if mode != "OFF" and d["verdict"] == "SELL" and not acted \
                and frozen == "none" and not where.endswith("(log only)"):
            sim = stp_sim(key)
            sim["sold"] += d["sell_n"]
            if d["zone"] in ("A", "LOCK93"):
                sim["locked"] = True
        row = dict(extra or {})
        row.update({"time": now_text, "bot": bot, "where": where,
                    "key": key, "secs_left": "" if d["secs_left"] is None
                    else int(d["secs_left"]), "held": d["held"],
                    "mult": d["mult"], "p_hat": d["p_hat"],
                    "p_src": d["p_src"], "S": d["S"], "H": d["H"],
                    "lock_n": d["lock_n"], "zone": d["zone"] or "",
                    "verdict": d["verdict"], "sell_n": d["sell_n"],
                    "frozen_exit": frozen, "acted": acted,
                    "alt_if_mid": d["alt_if_mid"], "reason": d["reason"]})
        stp_csv(csv_path, row)
        sig = (d["verdict"], d["zone"], frozen)
        if _STP_SEEN.get(key) != sig:
            _STP_SEEN[key] = sig
            if d["verdict"] == "SELL" and where.endswith("(log only)"):
                tail = (" — LOG ONLY: nothing was sold%s" % (
                    "" if frozen in ("none", "not booked yet") else
                    "; the frozen %s rule would fire here too" % frozen))
            elif d["verdict"] == "SELL" and frozen != "none":
                tail = (" — NOT acted: the frozen %s rule owns this pass"
                        % frozen)
            elif d["verdict"] == "SELL" and not acted:
                tail = (" — %s: nothing was sold" % (
                    "SHADOW" if mode == "SHADOW" else where))
            else:
                tail = ""
            log_fn("SMART TP (%s, %s) %s — %s%s" % (
                mode, where, key, stp_says(d), tail))
    except Exception:
        pass
# ===== END SMART TAKE-PROFIT ENGINE stp-1 ==============================

# ===== SMART TAKE-PROFIT — Polymarket US glue (v5) ===================
STP_CSV_F = os.path.join(HERE, "smart_tp_shadow_pmus.csv")
_STP_CTX = {"st": None, "client": None}
_STP_RESTING_LAST = {}
_STP_PAUSED_SEEN = set()


def _stp_pmus_frozen(pos, bid, mid, entry, tp_target, stop_line, now):
    """Which frozen exit fires on this read — the same tests and order
    as _exits_one."""
    if bid is None:
        return "no bid"
    if bid >= tp_target or (mid is not None and mid >= tp_target
                            and bid >= tp_target - EXIT_MID_ASSIST):
        return "TP"
    if bid <= stop_line:
        return "STOP"
    wend = pos.get("wend")
    if wend and 0 < wend - now <= BAILOUT_SECONDS_LEFT and bid < entry:
        return "BAILOUT"
    return "none"


def stp_pmus_check(st, client, pos, bid, mid, entry, tp_target,
                   stop_line, now, where="exit watch", allow_act=True):
    """Smart take-profit look at one open position on the bid/mid the
    exit watch just read. Acts (LIVE only) only when no frozen exit
    fires. Returns True only when it sent a sell."""
    if stp_mode() == "OFF" or tp_target is None:
        return False
    try:
        held = int(pos.get("contracts") or 0)
        wend = pos.get("wend")
        left = (wend - now) if wend else None
        ask = None
        if bid is not None and mid is not None and mid > bid:
            ask = round(2 * mid - bid, 4)
        key = "%s %s %s" % (pos.get("coin"), pos.get("side"),
                            pos.get("idem") or pos.get("market_slug"))
        sim = stp_sim(key)
        live = stp_mode() == "LIVE"
        frozen = _stp_pmus_frozen(pos, bid, mid, entry, tp_target,
                                  stop_line, now)
        d = stp_decide("15m", entry, held if live else held - sim["sold"],
                       bid, left, ask, pos.get("fair"), FEE_COEF, 0.0,
                       pos.get("stp_locked") if live else sim["locked"])
        act = (live and allow_act and frozen == "none"
               and d["verdict"] == "SELL" and not pos.get("stp_unclear"))
        stp_record("pmus", STP_CSV_F, key, where, d, frozen, act,
                   {"side": pos.get("side"), "entry": entry,
                    "bid": "" if bid is None else bid,
                    "ask": "" if ask is None else ask, "bid_age_s": 0},
                   log_line, now_ct().strftime("%Y-%m-%d %H:%M:%S"))
        if not allow_act and frozen in ("TP", "STOP", "BAILOUT") \
                and key not in _STP_PAUSED_SEEN:
            _STP_PAUSED_SEEN.add(key)
            log_line("EXITS PAUSED %s %s — the frozen %s rule would fire on "
                     "this %sc bid, but the exit watch does not run while "
                     "a resting bid is babysat (it acts on the next main-"
                     "loop pass). Log only — see the CHANGELOG proposal."
                     % (pos.get("coin"), pos.get("side"), frozen,
                        fmt_cents(bid)))
        if not act:
            return False
        return _stp_pmus_sell(st, client, pos, bid, min(d["sell_n"], held),
                              d)
    except Exception as exc:
        _note_once_per("stp:%s" % pos.get("market_slug"), 300,
                       "SMART TP problem on %s (%s: %s) — nothing was "
                       "sold by it; the frozen exits are unaffected."
                       % (pos.get("market_slug"), type(exc).__name__, exc))
        return False


def _stp_pmus_sell(st, client, pos, bid, n, d):
    """LIVE only: one IOC sell at the bid with the venue's verified sell
    intents (as _exits_one). Never re-sent: a failed request or an
    unclear fill sets stp_unclear and the smart rule leaves it alone."""
    total = int(pos["contracts"])
    n = min(int(n), total)
    if n < 1:
        return False
    intent = "ORDER_INTENT_SELL_LONG" if pos["side"] == "Up" \
        else "ORDER_INTENT_SELL_SHORT"
    yes_price = _exit_sell_yes_price(client, pos["market_slug"],
                                     pos["side"], bid)
    side_price = yes_price if pos["side"] == "Up" \
        else round(1.0 - yes_price, 4)
    pos["stp_sells"] = int(pos.get("stp_sells", 0)) + 1
    idem = "%s-exst%d" % (pos.get("idem") or "pos", pos["stp_sells"])
    ok, info = place_order_live(client, pos["market_slug"], intent,
                                yes_price, n, idem)
    if not ok:
        if "request failed" in str(info):
            # it may have landed: stop ALL sells on it (as the frozen
            # exits do for their own unclear sells) — never oversell.
            pos["stp_unclear"] = True
            pos["exit_unclear"] = True
        save_state(st)
        log_line("SMART TP SELL FAILED %s %s — zone %s, %d at %sc: %s%s"
                 % (pos["coin"], pos["side"], d["zone"], n,
                    fmt_cents(side_price), info,
                    " It may have landed: NO further sells on this "
                    "position (smart or frozen) — check the Polymarket "
                    "US app; it settles the normal way."
                    if pos.get("stp_unclear") else ""))
        return True
    filled = info["filled"]
    if filled is None:
        pos["stp_unclear"] = True
        pos["exit_unclear"] = True
        save_state(st)
        log_line("SMART TP SELL UNCLEAR %s %s — order %s: the answer did "
                 "not say what filled. No more sells on it (smart or frozen); check "
                 "the Polymarket US app." % (pos["coin"], pos["side"],
                                             info["order_id"]))
        return True
    filled = min(int(filled), total)
    if filled <= 0:
        save_state(st)
        log_line("SMART TP SELL %s %s — zone %s, nothing filled (the book "
                 "moved). Next pass looks again." % (pos["coin"],
                                                    pos["side"], d["zone"]))
        return True
    frac = filled / float(total)
    cost_part = round(pos["cost"] * frac, 4)
    fee_part = round(pos.get("fee", 0.0) * frac, 4)
    proceeds = round(filled * side_price, 4)
    sell_fee = fee_estimate(filled, side_price)
    pnl = round(proceeds - sell_fee - cost_part - fee_part, 2)
    day = today_ct()
    st["days"][day] = round(st["days"].get(day, 0.0) + pnl, 2)
    st["totals"]["net"] = round(st["totals"]["net"] + pnl, 2)
    if d["zone"] == "A":
        pos["stp_locked"] = True
    if filled >= total:
        st["open"].remove(pos)
        st["totals"]["closed"] += 1
        st["totals"]["wins" if pnl >= 0 else "losses"] += 1
    else:
        pos["contracts"] = total - filled
        pos["cost"] = round(pos["cost"] - cost_part, 4)
        pos["fee"] = round(pos.get("fee", 0.0) - fee_part, 4)
    save_state(st)
    log_line("SMART TP SOLD %s %s — zone %s: %d of %d at %sc, P&L %+.2f "
             "banked; %d still riding. | net %+.2f"
             % (pos["coin"], pos["side"], d["zone"], filled, total,
                fmt_cents(side_price), pnl, total - filled,
                st["totals"]["net"]))
    return True


def stp_resting_tick():
    """ITEM 1/4 hook — LOG ONLY, every mode. The PMUS exit watch does
    not run while a resting bid is babysat; this looks at the open
    positions during that wait (one public bid read per position at
    most every EXIT_POLL_S) and logs what the smart engine and the
    frozen exits WOULD do. It never sells."""
    st, client = _STP_CTX["st"], _STP_CTX["client"]
    if stp_mode() == "OFF" or st is None:
        return
    now = time.time()
    for pos in list(st.get("open") or []):
        try:
            k = pos.get("idem") or pos.get("market_slug")
            if now - _STP_RESTING_LAST.get(k, 0.0) < EXIT_POLL_S:
                continue
            _STP_RESTING_LAST[k] = now
            wend = pos.get("wend")
            if wend and now > wend:
                continue
            entry, tp_target, stop_line = _exit_lines(pos)
            if tp_target is None:
                continue
            bid, mid = fetch_live_bid(pos["market_slug"], pos["side"])
            stp_pmus_check(st, client, pos, bid, mid, entry, tp_target,
                           stop_line, now,
                           where="resting wait (log only)",
                           allow_act=False)
        except Exception:
            continue
# ===== end smart take-profit glue ====================================


SIT_FILE = os.path.join(HERE, "sit_lanes.txt")
_SIT_CACHE = {"ts": 0.0, "lanes": set()}
_SIT_LOGGED = set()


def sit_lane_set():
    """INSTRUMENT SHUFFLE hook (2026-12-02, Travell's
    order): the lane names listed in sit_lanes.txt beside
    this executor are SAT OUT — new signals for them are
    marked seen and skipped (positions already open still
    settle, and the TP97 gate still guards them). The file
    is re-read every ~20 seconds, so a shuffle update lands
    with NO restart: drop the new sit_lanes.txt in the
    folder and the next signals obey it. A missing file
    means nothing sits — exactly the old behavior."""
    now = time.time()
    if now - _SIT_CACHE["ts"] < 20:
        return _SIT_CACHE["lanes"]
    lanes = set()
    try:
        with open(SIT_FILE) as f:
            for line in f:
                name = line.strip().upper()
                if name and not name.startswith("#"):
                    lanes.add(name)
    except Exception:
        lanes = set()
    _SIT_CACHE["ts"] = now
    _SIT_CACHE["lanes"] = lanes
    return lanes


def _sit_skip(sig):
    """True when this signal's coin is sat out by the
    shuffle. Logs the skip once per coin per window — the
    caller has already marked the signal seen, so a sat
    lane costs one log line, not a flood."""
    coin = sig.get("coin")
    if coin is None or coin not in sit_lane_set():
        return False
    lk = (coin, sig.get("wstart"))
    if lk not in _SIT_LOGGED:
        _SIT_LOGGED.add(lk)
        log_line("SIT (shuffle) %s %s — the shuffle has "
                 "this lane sat out (sit_lanes.txt). The "
                 "signal is marked seen and no order is "
                 "placed."
                 % (coin, sig.get("market_slug")))
    return True


P1_SHADOW_CSV = os.path.join(HERE, "p1_shadow_pmus.csv")
P1_EDGE_ASSUMED = 0.02    # the vet's own minimum net edge
                          # (EDGE_MIN in vet_signal.py). Used
                          # ONLY by the shadow logger below:
                          # the most conservative worth of a
                          # call is called + fee + this.
P1_GATE_ON = True         # P1 GATE LIVE (2026-12-03,
                          # Travell's order: "build it...
                          # fix this shit"): the check below
                          # is no longer a shadow. A take
                          # price that pays past the model's
                          # fair value for the side (after
                          # the taker fee) is SKIPPED.
P1_GATE_ENABLED = False   # PARITY BUILD (2026-12-09,
                          # Travell's order: "make it like
                          # the paper — I don't give a fuck
                          # about no gates"): the P1
                          # fill-price edge re-check is
                          # DISABLED. _p1_shadow_log
                          # returns False immediately, so
                          # the gate can never skip a take;
                          # the executor takes every scout
                          # call for its live lanes exactly
                          # as the paper book takes them.
                          # Set this back to True (with
                          # P1_GATE_ON still True) to
                          # restore the gate.


def _p1_shadow_log(prep, ask, take):
    """P1 GATE (2026-12-03, Arie's Green Proposal P1, made
    LIVE on Travell's order "build it... fix this shit";
    it ran as a shadow logger earlier the same day):
    before a buy is placed, price the edge at the price
    actually being paid. Worth is the model's fair value
    for the side (prep["fair"], the scout's probability)
    when the call carries one; when it does not, fall
    back to the conservative floor the shadow used:
    called + fee at called + the vet's 2c minimum edge.
    Net edge = worth - take - the taker fee at the take.
    Negative = the pay-up runs past what the model says
    the side is worth, so the pick is SKIPPED (this
    returns True). Every evaluation is written to the
    CSV, kept or skipped. Returns False on any internal
    error — the gate must never break an order."""
    if not P1_GATE_ENABLED:
        return False  # PARITY BUILD (2026-12-09): the gate
                      # is disabled by Travell's order — it
                      # never logs, never writes the CSV and
                      # never skips a take.
    try:
        called = float(prep["price"])
        fee_take = FEE_COEF * take * (1.0 - take)
        fair = prep.get("fair")
        if fair is not None:
            worth = float(fair)
        else:
            fee_called = FEE_COEF * called * (1.0 - called)
            worth = called + fee_called + P1_EDGE_ASSUMED
        net_edge = worth - take - fee_take
        would_skip = net_edge < 0
        new = not os.path.exists(P1_SHADOW_CSV)
        with open(P1_SHADOW_CSV, "a", newline="",
                  encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["ts", "coin", "slug", "side",
                            "called", "ask", "take",
                            "slippage_c", "fee_take_c",
                            "net_edge_at_take_c",
                            "would_skip"])
            w.writerow([time.strftime("%Y-%m-%dT%H:%M:%S"),
                        prep["coin"], prep["slug"],
                        prep["side"], "%.4f" % called,
                        "" if ask is None else "%.4f" % ask,
                        "%.4f" % take,
                        "%.2f" % ((take - called) * 100),
                        "%.2f" % (fee_take * 100),
                        "%.2f" % (net_edge * 100),
                        "YES" if would_skip else "no"])
        log_line("P1 GATE %s %s %s — called %sc, take "
                 "%sc (slippage %+.1fc): model edge at the "
                 "paid price %+.1fc — %s."
                 % (prep["coin"], prep["slug"], prep["side"],
                    fmt_cents(called), fmt_cents(take),
                    (take - called) * 100, net_edge * 100,
                    "SKIP — the pay-up ate the edge, no order"
                    if would_skip else
                    "keep — the edge survives the price"))
        return bool(would_skip and P1_GATE_ON)
    except Exception:
        return False  # the gate must never break an order


def reprice_to_market(prep):
    """FILL FIX (2026-11-28, Travell's order — 'be more
    like the paper bot'): reprice one prepared order at the
    LIVE ask, capped, so the order is marketable the moment
    it is placed instead of resting at the scout's called
    price waiting for a dip that mostly comes when the pick
    sours. Paper books at the scout's price instantly; this
    is how the live bot takes the same fill. Rules:
      * Never pay above the pick's tier cap (prep["cap"]).
      * If the live ask is at or under the anchored limit,
        the prep is untouched — the order is already
        marketable at the anchor.
      * If the book cannot be read, the prep is untouched
        (the anchored behavior, exactly as before).
      * Sizing, cost and the fee guard are recomputed off
        the taken price, so the stake still caps the most
        this trade can lose.
    Mutates prep in place. Returns False only when the
    repriced order cannot stand (size or fee guard) — the
    caller then skips the pick."""
    ask = fetch_live_ask(prep["slug"], prep["side"])
    if ask is None or ask <= prep["limit_price"]:
        if _p1_shadow_log(prep, ask, prep["limit_price"]):
            return False
        return True
    take = round(min(ask, prep["cap"]), 4)
    if take <= prep["limit_price"]:
        return True
    contracts = int(math.floor(prep["stake"] / take))
    if contracts < 1:
        log_line("SKIP %s %s %s — FILL FIX: the live ask is "
                 "%sc and the $%.2f stake cannot buy even "
                 "one contract at the capped take price "
                 "%sc. No order."
                 % (prep["coin"], prep["slug"], prep["side"],
                    fmt_cents(ask), prep["stake"],
                    fmt_cents(take)))
        return False
    if not fee_within_max_win(contracts, take):
        log_line("SKIP %s %s %s — FILL FIX: at the live "
                 "ask %sc the modeled taker fee would eat "
                 "more than half the max win. No order."
                 % (prep["coin"], prep["slug"], prep["side"],
                    fmt_cents(ask)))
        return False
    if _p1_shadow_log(prep, ask, take):
        return False
    old_limit = prep["limit_price"]
    prep["limit_price"] = take
    prep["contracts"] = contracts
    prep["cost"] = round(contracts * take, 4)
    if prep["side"] == "Up":
        prep["yes_price"] = round(take, 4)
    else:
        prep["yes_price"] = round(1.0 - take, 4)
    prep["bump_txt"] = (" (FILL FIX — live ask %sc, taking "
                        "at %sc up to the %sc cap; scout "
                        "called %sc)"
                        % (fmt_cents(ask), fmt_cents(take),
                           fmt_cents(prep["cap"]),
                           fmt_cents(prep["price"])))
    log_line("FILL FIX %s %s %s — live ask %sc vs scout "
             "price %sc: order repriced %sc -> %sc, %d "
             "contracts, $%.2f max. Taking the market now "
             "instead of waiting for a dip."
             % (prep["coin"], prep["slug"], prep["side"],
                fmt_cents(ask), fmt_cents(prep["price"]),
                fmt_cents(old_limit), fmt_cents(take),
                contracts, prep["cost"]))
    return True


def fetch_market_rules(client, market_slug):
    """Read the per-market minimumTradeQty and
    orderPriceMinTickSize from the market payload (public
    gateway read through the SDK — no key involved).
    Returns (min_qty, tick) where either may be None if the
    payload does not carry it, or (None, None) on a read
    failure (the caller decides; a failed read skips the
    order — fail closed)."""
    try:
        resp = client.markets.retrieve_by_slug(market_slug)
    except Exception:
        return None, None
    market = resp.get("market") if isinstance(resp, dict) else None
    if not isinstance(market, dict):
        market = resp if isinstance(resp, dict) else {}
    min_qty = market.get("minimumTradeQty")
    tick = market.get("orderPriceMinTickSize")
    try:
        min_qty = float(min_qty) if min_qty is not None else None
    except (TypeError, ValueError):
        min_qty = None
    try:
        tick = float(tick) if tick is not None else None
    except (TypeError, ValueError):
        tick = None
    return min_qty, tick


def fmt_price(v):
    """Amount value string: up to 4 decimals, no trailing zeros
    (0.55 -> '0.55', 0.505 -> '0.505')."""
    s = "%.4f" % v
    return s.rstrip("0").rstrip(".") if "." in s else s


def fmt_cents(price):
    """Cents display for a 0-1 price, trailing zeros trimmed
    (0.40 -> '40', 0.405 -> '40.5'). PMUS ticks can be
    half-cents, so decimals are kept when real."""
    s = "%.3f" % (price * 100)
    return s.rstrip("0").rstrip(".") if "." in s else s


# DOUBLE-BUY GUARD (2026-12-03, Travell's order; Orion's
# audit + Arie's L4/L5): a placement whose POST raised may
# have landed anyway. Its failure string carries this tag
# so every caller can tell "may have landed" apart from a
# clean refusal: tagged failures place NOTHING more (no
# heat fallback, no blind re-sell) and log a check-the-app
# line, exactly as first_strike already treats them.
ORDER_UNCLEAR_TAG = "ORDER_UNCLEAR: "
_FINAL_ORDER_STATES = ("ORDER_STATE_FILLED",
                       "ORDER_STATE_CANCELED",
                       "ORDER_STATE_EXPIRED",
                       "ORDER_STATE_REJECTED")


def place_order_live(client, market_slug, intent, yes_price,
                     contracts, idem_key,
                     tif="TIME_IN_FORCE_IMMEDIATE_OR_CANCEL"):
    """POST one real limit buy through the SDK. LIVE mode only.
    Returns (ok, info): on success info has order_id and filled
    (contracts actually bought, or None if the exchange's
    answer did not say); on failure info is a plain-English
    problem string. An IOC order that fills 0 is NOT an error —
    the book just had nothing at our price. A GTC order
    (tif=RESTING_TIF) that fills 0 at placement is also NOT an
    error — it is resting in the book and the caller polls it.
    This call is made EXACTLY ONCE per placement and is never
    retried: the SDK does not retry order POSTs, and neither
    do we."""
    params = {
        "marketSlug": market_slug,
        "intent": intent,
        "type": "ORDER_TYPE_LIMIT",
        "price": {"value": fmt_price(yes_price), "currency": "USD"},
        "quantity": contracts,
        "tif": tif,
        "manualOrderIndicator": "MANUAL_ORDER_INDICATOR_AUTOMATIC",
        "synchronousExecution": False,
    }
    try:
        resp = client.orders.create(params)
    except Exception as exc:
        return False, (ORDER_UNCLEAR_TAG
                       + "the order request failed (%s). Because "
                       "an order POST is never retried, treat "
                       "this as NOT placed — but if that message "
                       "suggests the request may have landed, "
                       "check the Polymarket US app before "
                       "trusting the book. Idempotency ref for "
                       "this attempt: %s"
                       % (str(exc)[:300], idem_key))
    if not isinstance(resp, dict) or not resp.get("id"):
        return False, ("Polymarket US answered without an order "
                       "id: %s — treat as NOT placed and tell "
                       "Orion the exact text." % str(resp)[:300])
    order_id = resp["id"]
    executions = resp.get("executions") or []
    _remember_fill_report(order_id, executions=executions)
    for e in executions:
        if isinstance(e, dict) \
                and e.get("type") == "EXECUTION_TYPE_REJECTED":
            return False, ("Polymarket US REJECTED the order "
                           "(order %s): %s — nothing was bought."
                           % (order_id,
                              e.get("orderRejectReason")
                              or e.get("text") or "no reason given"))
    filled = 0.0
    saw_fill = False
    for e in executions:
        if isinstance(e, dict) and e.get("type") in (
                "EXECUTION_TYPE_FILL",
                "EXECUTION_TYPE_PARTIAL_FILL"):
            try:
                filled += float(e.get("lastShares") or 0)
                saw_fill = True
            except (TypeError, ValueError):
                pass
    if not saw_fill:
        # Async execution: the create answer carried no fills.
        # ONE status read (never a re-placement) to learn the
        # fill before deciding what to track.
        time.sleep(2)
        state_now = None
        try:
            got = client.orders.retrieve(order_id)
            order = got.get("order") if isinstance(got, dict) \
                else None
            if not isinstance(order, dict):
                order = got if isinstance(got, dict) else {}
            _remember_fill_report(order_id, order=order)
            cum = order.get("cumQuantity")
            filled = float(cum) if cum is not None else None
            state_now = order.get("state")
            if state_now == "ORDER_STATE_REJECTED":
                return False, ("Polymarket US REJECTED the "
                               "order (order %s) — nothing was "
                               "bought." % order_id)
        except Exception:
            filled = None
    if filled == 0 and state_now not in _FINAL_ORDER_STATES:
        # A zero read is a CONFIRMED zero only when the
        # order has reached a final state. An async IOC can
        # still be working at the 2-second read and fill
        # late; trusting that zero sends the caller into a
        # resting bid or heat re-attack that can fill too —
        # a second, unbooked position. Re-read a few times;
        # still not final, the fill is UNKNOWN (None) and
        # every caller treats None as unclear: place
        # nothing more.
        for _try in range(3):
            if filled:
                break
            time.sleep(1.5)
            cum2, state2 = read_order_fill(client, order_id)
            if cum2 is not None:
                filled = cum2
            if state2 is not None:
                state_now = state2
            if state_now in _FINAL_ORDER_STATES:
                break
        if not filled and state_now not in _FINAL_ORDER_STATES:
            filled = None
    if filled is not None and filled == int(filled):
        filled = int(filled)
    info = {"order_id": order_id, "filled": filled}
    return True, info


def read_order_fill(client, order_id):
    """ONE status read on an order — the same
    client.orders.retrieve path place_order_live uses for
    async fills. Returns (filled, state): filled is the
    cumulative filled quantity as a float, or None if the
    answer did not carry one (or the read failed); state is
    the exchange's ORDER_STATE_* string or None."""
    try:
        got = client.orders.retrieve(order_id)
    except Exception:
        return None, None
    order = got.get("order") if isinstance(got, dict) else None
    if not isinstance(order, dict):
        order = got if isinstance(got, dict) else {}
    _remember_fill_report(order_id, order=order)
    cum = order.get("cumQuantity")
    try:
        filled = float(cum) if cum is not None else None
    except (TypeError, ValueError):
        filled = None
    if filled is not None and filled == int(filled):
        filled = int(filled)
    return filled, order.get("state")


def cancel_order_live(client, order_id, market_slug):
    """Cancel one order: POST /v1/order/{orderId}/cancel via
    the SDK — client.orders.cancel(order_id, {"marketSlug":
    slug}) (shape verified against the docs/SDK research,
    2026-11-22). Returns True if the cancel call went
    through, False if it errored or the SDK has no cancel
    method. A False here never triggers a replacement order —
    the caller logs it for a human app check."""
    cancel = getattr(getattr(client, "orders", None),
                     "cancel", None)
    if cancel is None:
        return False
    try:
        cancel(order_id, {"marketSlug": market_slug})
        return True
    except Exception:
        return False


_RESTING_DEPTH = [0]


def resting_order_flow(client, coin, slug, side, price,
                       limit_price, yes_price, intent, contracts,
                       wend, idem_key, bump_txt):
    """QUEUE DRAIN wrapper (2026-12-03, Travell's order):
    only ONE resting bid is ever babysat at a time. A pick
    handled by the queue drain while another bid is being
    watched gets "fallback" here, so its caller runs the
    instant heat path NOW instead of queueing behind the
    wait — that queue was the 128-second lag. The real
    lifecycle is _resting_order_flow_inner, unchanged."""
    if _RESTING_DEPTH[0] > 0:
        log_line("RESTING BID deferred %s %s — another "
                 "resting bid is already being babysat; "
                 "this pick takes the instant heat path "
                 "instead of queueing behind the wait."
                 % (coin, slug))
        return "fallback", 0, None
    _RESTING_DEPTH[0] += 1
    try:
        return _resting_order_flow_inner(
            client, coin, slug, side, price, limit_price,
            yes_price, intent, contracts, wend, idem_key,
            bump_txt)
    finally:
        _RESTING_DEPTH[0] -= 1


def _resting_order_flow_inner(client, coin, slug, side, price,
                       limit_price, yes_price, intent, contracts,
                       wend, idem_key, bump_txt):
    """RESTING BID lifecycle for one signal (LIVE mode).
    Places ONE GTC limit order at the limit price the caller
    already computed (anchored limit / tiered cap — unchanged) and
    babysits it: poll the status every RESTING_POLL_S seconds
    until it fills, the window runs down to
    RESTING_CANCEL_LEFT seconds, STOP.txt appears, or the
    exchange ends the order. The unfilled remainder is
    cancelled at the deadline / kill switch, with ONE final
    status read afterwards so a fill that raced the cancel is
    still booked. There is never a second live order for the
    signal, and an unclear outcome is logged for a human app
    check — never re-placed. While this runs, the signal is
    inside handle_signal, so it holds its MAX_OPEN slot: no
    other signal is handled until this one books or closes.

    Returns (status, filled, order_id):
      "filled"   — filled qty (> 0) to book exactly like an
                   IOC fill, at the limit price
      "closed"   — finished with nothing (more) to book;
                   everything already logged
      "fallback" — GTC unavailable or placement errored; the
                   caller runs the existing IOC heat loop
    """
    orders_api = getattr(client, "orders", None)
    if orders_api is None \
            or not hasattr(orders_api, "cancel") \
            or not hasattr(orders_api, "retrieve"):
        log_line("RESTING BID unavailable %s %s — this SDK "
                 "build has no order cancel/status support, "
                 "so no resting bid was placed. Falling back "
                 "to the heat attacks for this signal."
                 % (coin, slug))
        return "fallback", 0, None
    if wend is None:
        log_line("RESTING BID unavailable %s %s — the signal "
                 "carries no window end, so there is no "
                 "deadline to babysit a resting bid against. "
                 "Falling back to the heat attacks for this "
                 "signal." % (coin, slug))
        return "fallback", 0, None
    ok, info = place_order_live(client, slug, intent, yes_price,
                                contracts, idem_key,
                                tif=RESTING_TIF)
    if not ok:
        if str(info).startswith(ORDER_UNCLEAR_TAG):
            log_line("RESTING BID unclear %s %s %s @ %sc — "
                     "%s The placement may have landed, so "
                     "NO heat fallback runs for this pick — "
                     "check the Polymarket US app before "
                     "trusting the book."
                     % (coin, slug, side, fmt_cents(price),
                        info))
            return "closed", 0, None
        log_line("RESTING BID failed %s %s %s @ %sc — %s "
                 "Falling back to the heat attacks for this "
                 "signal."
                 % (coin, slug, side, fmt_cents(price), info))
        return "fallback", 0, None
    order_id = info["order_id"]
    filled = info["filled"]
    last_cum = filled if isinstance(filled, (int, float)) \
        else None
    if last_cum is not None and last_cum >= contracts:
        return "filled", last_cum, order_id
    log_line("RESTING BID placed %s %s %s @ %sc%s (YES-side "
             "price %s) — Polymarket US order %s is live in "
             "the book at the limit: %s contracts, $%.2f max. "
             "It stays there until it fills, the window runs "
             "down to %ds left, or STOP.txt appears."
             % (coin, slug, side, fmt_cents(price), bump_txt,
                fmt_price(yes_price), order_id, contracts,
                round(contracts * limit_price, 4),
                RESTING_CANCEL_LEFT))
    while True:
        cum, state = read_order_fill(client, order_id)
        if cum is not None:
            last_cum = cum if last_cum is None \
                else max(last_cum, cum)
        if state in ("ORDER_STATE_REJECTED",
                     "ORDER_STATE_CANCELED",
                     "ORDER_STATE_EXPIRED"):
            if last_cum:
                log_line("RESTING BID ended %s %s %s — order "
                         "%s closed by the exchange (%s) with "
                         "%s of %s contracts filled. Booking "
                         "the filled part only."
                         % (coin, slug, side, order_id, state,
                            last_cum, contracts))
                return "filled", last_cum, order_id
            log_line("RESTING BID ended %s %s %s — order %s "
                     "was closed by the exchange (%s) before "
                     "anything filled. $0 spent. No position "
                     "opened."
                     % (coin, slug, side, order_id, state))
            return "closed", 0, order_id
        if last_cum is not None and last_cum >= contracts:
            return "filled", last_cum, order_id
        if state == "ORDER_STATE_FILLED" and last_cum is None:
            log_line("RESTING BID unclear %s %s %s — order %s "
                     "reports FILLED but no filled quantity "
                     "could be read. NOT booking a position — "
                     "check the Polymarket US app for this "
                     "order before trusting the book."
                     % (coin, slug, side, order_id))
            return "closed", 0, order_id
        stop_hit = kill_switch_on()
        secs_left = wend - time.time()
        if stop_hit or secs_left <= RESTING_CANCEL_LEFT:
            reason = ("STOP.txt appeared" if stop_hit else
                      "the window is down to %ds left"
                      % int(secs_left))
            cancelled = cancel_order_live(client, order_id,
                                          slug)
            # ONE final status read: a fill may have raced
            # the cancel.
            cum2, state2 = read_order_fill(client, order_id)
            final = last_cum
            if cum2 is not None:
                final = cum2 if final is None \
                    else max(final, cum2)
            if final:
                log_line("RESTING BID partial %s %s %s — %s "
                         "of %s contracts filled before the "
                         "cancel (%s). Booking the filled part "
                         "only."
                         % (coin, slug, side, final, contracts,
                            reason))
                return "filled", final, order_id
            if not cancelled or state2 is None:
                log_line("RESTING BID unclear %s %s %s — "
                         "order %s: the cancel or the final "
                         "status read did not come back clean "
                         "(%s), and no fill could be confirmed. "
                         "NOT booking anything and NOT placing "
                         "a replacement — check the Polymarket "
                         "US app: if this order is still live "
                         "there, cancel it by hand."
                         % (coin, slug, side, order_id, reason))
                return "closed", 0, order_id
            log_line("RESTING BID cancelled %s %s %s — order "
                     "%s never filled; cancelled because %s. "
                     "$0 spent. No position opened."
                     % (coin, slug, side, order_id, reason))
            return "closed", 0, order_id
        stp_resting_tick()   # v5 (Item 1/4): LOG ONLY during the wait
        exits_during_wait_tick()
        if secs_left > RESTING_CANCEL_LEFT + 30:
            queue_drain_tick()
        status_tick(note="babysitting a resting bid")
        time.sleep(RESTING_POLL_S)


# ============ QUEUE DRAIN (2026-12-03, Travell's order) ============
# The resting-bid babysit used to freeze the whole executor:
# while one bid was watched, new calls sat unread in the vet
# file and the exit watch stalled (the stp_resting_tick
# docstring admits the exit half). The Dec 2 USDCAD loss
# rode in on a 128-second version of this lag. The babysit
# loop now ticks two things on every poll:
#   * exits_during_wait_tick — the REAL exit pass, so the
#     banner's "checked every 3s per position" promise
#     holds during waits too;
#   * queue_drain_tick — new calls are collected and
#     handled NOW, one at a time; a call handled mid-wait
#     never starts a second babysit (see the
#     resting_order_flow wrapper), its order takes the
#     instant heat path instead.
_DRAIN_CTX = {"fn": None}
_DRAIN_BUSY = {"on": False}


def register_drain(fn):
    _DRAIN_CTX["fn"] = fn


def queue_drain_tick():
    """Run the registered new-signal drain once, unless a
    drain is already running. Never raises — a drain
    problem must not break the babysit it rides inside."""
    fn = _DRAIN_CTX.get("fn")
    if fn is None or _DRAIN_BUSY["on"]:
        return
    _DRAIN_BUSY["on"] = True
    try:
        fn()
    except Exception:
        pass
    finally:
        _DRAIN_BUSY["on"] = False


def exits_during_wait_tick():
    """Run the real exit watch once during a resting-bid
    wait, using the same st/client the smart-TP resting
    hook uses (_STP_CTX, refreshed by every main-loop
    exit pass). Never raises."""
    try:
        st, client = _STP_CTX["st"], _STP_CTX["client"]
        if st is None or client is None:
            return
        exits_watch(st, client)
    except Exception:
        pass


# ========================= ORDER LOGIC ==============================

def daily_loss_hit(st):
    """Daily loss guard (Travell's Nov 24 order, 'stoploss giard').
    Uses the per-day net already booked in st["days"] by
    handle_settle (CT date). When today's net is at or below
    -DAILY_LOSS_STOP_USD, no NEW orders are placed for the rest
    of the day. Open positions still settle normally, STOP.txt
    is unchanged, and the guard resets automatically at midnight
    CT because today_ct() rolls to a new date key."""
    if DAILY_LOSS_STOP_USD is None or DAILY_LOSS_STOP_USD <= 0:
        return False
    return st.get("days", {}).get(today_ct(), 0.0) <= -DAILY_LOSS_STOP_USD


def prepare_order(st, sig):
    """Validate one scout signal and price its order — the
    front half of the old handle_signal, split out 2026-11-23
    so the multi-pick group handler prepares its picks through
    the exact same checks and math. Returns a prep dict
    (coin, slug, side, price, fair, limit_price, bump_txt,
    intent, yes_price, contracts, cost, idem_key, wstart,
    wend) or None when the signal is skipped (every skip is
    logged here, exactly as before). Market rules and the
    balance check are NOT done here — see apply_market_rules
    and execute_prepared / handle_signal_group."""
    coin = sig.get("coin", "?")
    slug = sig.get("market_slug", "?")
    side = sig.get("side", "?")
    price = sig.get("price")
    wend = sig.get("wend")
    key = signal_key(sig)
    if key not in st["acted_signals"]:
        st["acted_signals"].append(key)
    if coin not in LANES:
        log_line("SKIP %s %s — coin %s is not on the executor "
                 "list (%s only). No order."
                 % (coin, slug, coin, ", ".join(LANES)))
        return None
    if side not in ("Up", "Down"):
        log_line("SKIP %s %s — the scout's side (%r) is not Up "
                 "or Down, so I cannot build an order. No order."
                 % (coin, slug, side))
        return None
    if price is None or price <= 0 or price >= 1:
        log_line("SKIP %s %s — the scout's signal has no usable "
                 "price (price=%s), so I cannot size an order. "
                 "No order." % (coin, slug, price))
        return None
    if wend is not None:
        left = wend - time.time()
        if left < MIN_SECONDS_LEFT:
            log_line("SKIP %s %s %s — only %ds left in this "
                     "5-minute window (or it already closed). "
                     "Stale signals are never chased. No order."
                     % (coin, slug, side, int(left)))
            return None
    if kill_switch_on():
        log_line("SKIP %s %s — STOP.txt is in the folder, so "
                 "the kill switch is ON. No new orders until "
                 "STOP.txt is deleted." % (coin, slug))
        return None
    if any(p["market_slug"] == slug for p in st["open"]):
        log_line("SKIP %s %s — a position is already open on "
                 "this market. No second order." % (coin, slug))
        return None
    if len(st["open"]) >= MAX_OPEN:
        log_line("SKIP %s %s — already at the max of %d open "
                 "position(s). No order." % (coin, slug, MAX_OPEN))
        return None
    if daily_loss_hit(st):
        log_line("SKIP %s %s — daily loss stop hit: today (%s) "
                 "net is $%.2f, stop is -$%.2f. No new orders today; "
                 "open positions still settle."
                 % (coin, slug, today_ct(),
                    st.get("days", {}).get(today_ct(), 0.0),
                    DAILY_LOSS_STOP_USD))
        return None
    # NOTIONAL ANCHOR (2026-11-24, Travell's order — the pump
    # fix, same as the Kalshi notional variant): the bid limit
    # is anchored at the SCOUT'S CALLED PRICE. The tier cap is
    # a CEILING only, never the bid. The wide bid this replaces
    # priced every order up to fair-minus-edge (or the tier
    # cap), so sizing ran off the cap price and a cheap seat
    # bought 1 contract — a 5c call with fair 0.68 bid 66c ->
    # 1 contract ($0.66 of the $1 stake); a 31.5c call bid
    # 68c -> 1 contract. Anchored, the same calls buy
    # floor(3.00 / price) contracts — 60 at 5c, 9 at 31.5c —
    # and the resting GTC bid waits for dips to the scout's
    # price instead of chasing the ask up. The +2c bump is
    # gone with the wide bid. Trade-off, plain: fewer fills
    # when the ask has already moved above the scout's price;
    # many more contracts when it hasn't. If the scout's price
    # is above the cap, the limit IS the cap (over max pay,
    # let it go — the resting bid finds nothing and $0 is
    # spent). A Down call priced under 1c now skips on the
    # YES-price check below (its YES-side price would exceed
    # 0.99) instead of bidding the wide limit — zero such
    # calls in the last 500 settled premium rows (min price
    # 2c), so this is a documented edge, not a live lane.
    # Every money figure below (size, cost, fees, balance
    # check, bookkeeping) runs off the bid price, so the
    # $3.00 stake still caps the most one trade can lose.
    fair = sig.get("prob")
    try:
        fair = float(fair) if fair is not None else None
    except (TypeError, ValueError):
        fair = None
    tier = bool(fair is not None and fair >= TIER_FLOOR)
    if tier:
        cap = min(fair - TIER_HAIRCUT, TIER_CEILING)
    else:
        cap = PRICE_CAP
    limit_price = round(min(price, cap), 4)
    capped = limit_price < price
    if capped:
        bump_txt = (" (limit %sc — CAPPED, scout asked %sc, "
                    "over the cap)"
                    % (fmt_cents(limit_price), fmt_cents(price)))
    elif tier:
        bump_txt = (" (limit %sc — anchored at the scout's "
                    "price; 90%%+ TIER cap %sc)"
                    % (fmt_cents(limit_price), fmt_cents(cap)))
    else:
        bump_txt = (" (limit %sc — anchored at the scout's "
                    "price; cap %sc)"
                    % (fmt_cents(limit_price), fmt_cents(cap)))
    # Side math: the scout's price is the ask for the side it
    # called. The exchange's price.value is ALWAYS the YES-side
    # price: buying Up sends the price itself (BUY_LONG); buying
    # Down at X sends 1.00 - X (BUY_SHORT).
    if side == "Up":
        intent = "ORDER_INTENT_BUY_LONG"
        yes_price = round(limit_price, 4)
    else:
        intent = "ORDER_INTENT_BUY_SHORT"
        yes_price = round(1.0 - limit_price, 4)
    if yes_price < 0.01 or yes_price > 0.99:
        log_line("SKIP %s %s %s — the YES-side price %.4f is "
                 "outside the 0.01-0.99 range the exchange "
                 "accepts. No order." % (coin, slug, side,
                                          yes_price))
        return None
    stake_now, stake_why = ladder_stake(st)
    if stake_now != STAKE_USD:
        log_line("BUILD-UP STAKE %s %s — %s, so this order "
                 "sizes off $%.2f."
                 % (coin, slug, stake_why, stake_now))
    contracts = int(math.floor(stake_now / limit_price))
    if contracts < 1:
        log_line("SKIP %s %s %s @ %.3f — the $%.2f stake cannot "
                 "buy even one contract at this price. No order."
                 % (coin, slug, side, limit_price, stake_now))
        return None
    cost = round(contracts * limit_price, 4)
    if not fee_within_max_win(contracts, limit_price):
        log_line("SKIP %s %s %s @ %sc — the modeled taker fee "
                 "would eat more than half the max win at this "
                 "price. No order." % (coin, slug, side,
                                       fmt_cents(limit_price)))
        return None
    idem_key = uuid.uuid4().hex
    return {"coin": coin, "slug": slug, "side": side,
            "price": price, "fair": fair, "cap": cap,
            "limit_price": limit_price, "bump_txt": bump_txt,
            "stake": stake_now,
            "intent": intent, "yes_price": yes_price,
            "contracts": contracts, "cost": cost,
            "idem_key": idem_key, "wstart": sig.get("wstart"),
            "wend": wend}


def apply_market_rules(client, prep):
    """LIVE-mode per-market checks for a prepared order — the
    market-rules block of the old handle_signal, split out
    2026-11-23 for the group handler: read the market's
    minimum size and price tick (fail closed when the payload
    cannot be read at all), snap an off-tick price to the
    nearest tick within the cap (2026-11-29), and
    raise the size to the market minimum when that still fits
    the stake. May raise prep["contracts"] / prep["cost"].
    Returns True when the order may proceed."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    limit_price = prep["limit_price"]
    yes_price = prep["yes_price"]
    contracts = prep["contracts"]
    stake = prep.get("stake", STAKE_USD)
    min_qty, tick = fetch_market_rules(client, slug)
    if min_qty is None and tick is None:
        log_line("SKIP %s %s %s — I could not read the market "
                 "payload, so I cannot check its minimum size "
                 "and price tick. Fail closed: no order."
                 % (coin, slug, side))
        return False
    if tick is not None:
        steps = yes_price / tick
        if abs(steps - round(steps)) > 1e-6:
            # TICK SNAP (2026-11-29, Travell's tap — "build
            # both fixes"): the scout quotes sub-cent prices
            # (0.8434), so a Down call's YES-side price can
            # land off the market's tick (0.1566 on a 0.01
            # tick) and the old code skipped the pick whole —
            # a live miss on the 0835z SOL Down call of
            # 2026-11-29. Now the YES price snaps to the
            # NEAREST tick (never more than half a tick of
            # movement), the side price is recomputed from
            # it, and if that nudges the side price over the
            # cap the YES price steps one tick toward cheaper
            # until the side price fits again. Size and cost
            # are recomputed off the snapped price, so the
            # stake still caps the loss. A snap that cannot
            # land inside 0.01-0.99 still skips, as before.
            snapped = round(int(math.floor(steps + 0.5))
                            * tick, 4)
            if side == "Up":
                new_limit = snapped
            else:
                new_limit = round(1.0 - snapped, 4)
            if new_limit > prep["cap"] + 1e-9:
                if side == "Up":
                    snapped = round(snapped - tick, 4)
                    new_limit = snapped
                else:
                    snapped = round(snapped + tick, 4)
                    new_limit = round(1.0 - snapped, 4)
            if snapped < 0.01 or snapped > 0.99 \
                    or new_limit < 0.01 or new_limit > 0.99:
                log_line("SKIP %s %s %s — the YES-side price "
                         "%s is not on this market's %s price "
                         "tick, and snapping it to the tick "
                         "lands outside the 0.01-0.99 range. "
                         "No order."
                         % (coin, slug, side,
                            fmt_price(yes_price),
                            fmt_price(tick)))
                return False
            new_contracts = int(math.floor(stake / new_limit))
            if new_contracts < 1:
                log_line("SKIP %s %s %s — snapping the price "
                         "to the tick leaves %sc, and the "
                         "$%.2f stake cannot buy even one "
                         "contract at that price. No order."
                         % (coin, slug, side,
                            fmt_cents(new_limit), stake))
                return False
            log_line("SNAPPED %s %s %s — the YES-side price "
                     "%s was off this market's %s tick; "
                     "snapped to %s (side price %sc -> %sc, "
                     "cap %sc). The exchange rejects off-tick "
                     "prices; the snap moves the price at "
                     "most half a tick."
                     % (coin, slug, side, fmt_price(yes_price),
                        fmt_price(tick), fmt_price(snapped),
                        fmt_cents(limit_price),
                        fmt_cents(new_limit),
                        fmt_cents(prep["cap"])))
            yes_price = snapped
            limit_price = new_limit
            prep["yes_price"] = yes_price
            prep["limit_price"] = limit_price
            prep["contracts"] = new_contracts
            prep["cost"] = round(new_contracts * new_limit, 4)
            contracts = new_contracts
    if min_qty is not None and contracts < min_qty:
        if min_qty * limit_price <= stake:
            contracts = min_qty
            if contracts == int(contracts):
                contracts = int(contracts)
            prep["contracts"] = contracts
            prep["cost"] = round(contracts * limit_price, 4)
            log_line("NOTE %s %s %s — raised the size to %s "
                     "contracts to meet this market's minimum "
                     "trade quantity (cost $%.2f, still inside "
                     "the $%.2f stake)."
                     % (coin, slug, side, contracts,
                        prep["cost"], stake))
        else:
            log_line("SKIP %s %s %s @ %sc — this market's "
                     "minimum trade is %s contracts ($%.2f), "
                     "which is over the $%.2f stake. No order."
                     % (coin, slug, side, fmt_cents(limit_price),
                        min_qty, min_qty * limit_price, stake))
            return False
    if min_qty is None or tick is None:
        log_line("NOTE %s %s %s — the market payload did not "
                 "carry %s, so that check ran on the scout's "
                 "quoted price and whole contracts."
                 % (coin, slug, side,
                    "the minimum-quantity and tick fields"
                    if min_qty is None and tick is None else
                    ("the minimum-quantity field"
                     if min_qty is None else "the tick field")))
    return True


def book_fill(st, prep, filled, order_id, attempt, balance):
    """Book a filled live order as an open position — the
    bookkeeping tail of the old handle_signal, split out
    2026-11-23 so the single-pick flow and the multi-pick
    group flow book fills identically. Costs run off the
    limit price, as before."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["price"]
    limit_price = prep["limit_price"]
    bump_txt = prep["bump_txt"]
    yes_price = prep["yes_price"]
    contracts = prep["contracts"]
    real_cost = round(filled * limit_price, 4)
    real_fee = fee_estimate(filled, limit_price)
    pos = {"coin": coin, "market_slug": slug, "side": side,
           "price": price, "limit_price": limit_price,
           "fair": prep["fair"], "yes_price": yes_price,
           "contracts": filled, "cost": real_cost,
           "fee": real_fee, "opened": now_ct().isoformat(),
           "day": today_ct(), "mode": "LIVE",
           "order_id": order_id, "idem": prep["idem_key"],
           "attempts": attempt,
           "wstart": prep["wstart"], "wend": prep["wend"]}
    rep = _FILL_REPORTS.get(str(order_id))
    if rep:
        pos["fill_report"] = rep
        avg = _reported_avg_px(rep)
        if avg is not None:
            pos["fill_avg_px_reported"] = avg
    st["open"].append(pos)
    st["totals"]["orders"] += 1
    save_state(st)
    _bp_stage_invalidate()
    if rep:
        avg = pos.get("fill_avg_px_reported")
        log_line("FILL TRUTH %s %s — order %s: we sent the YES-side "
                 "price %s (side limit %sc) and booked cost at the "
                 "limit; the exchange answer %s. The raw answer is "
                 "saved on the position as fill_report."
                 % (coin, side, order_id, fmt_price(yes_price),
                    fmt_cents(limit_price),
                    ("reports an average price of %s (raw field, "
                     "side not confirmed)" % fmt_price(avg))
                    if avg is not None else
                    "carried no average-price field I recognise"))
    log_line("BOUGHT %s %s @ %sc%s (YES-side price %s) — %s of "
             "%s contracts filled, cost $%.2f, modeled fee "
             "$%.2f (Polymarket US order %s; buying power before "
             "was $%.2f; idempotency ref %s) | open %d/%d"
             % (coin, side, fmt_cents(price), bump_txt,
                fmt_price(yes_price),
                filled, contracts, real_cost, real_fee,
                order_id, balance, prep["idem_key"],
                len(st["open"]), MAX_OPEN))


def run_heat_loop(st, prep, client):
    """The IOC heat loop of the old handle_signal, split out
    2026-11-23 for the group handler's per-pick fallback:
    place the IOC; only a CONFIRMED zero fill (filled == 0 —
    the exchange answered and nothing was bought) may be
    re-attacked, and only while the window still has
    HEAT_MIN_LEFT seconds. A failed request or an unclear
    answer (filled is None) is NEVER re-placed — the order
    may have landed. Returns (filled, order_id, attempt) on
    a fill, else None (every exit is logged here)."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["price"]
    limit_price = prep["limit_price"]
    bump_txt = prep["bump_txt"]
    yes_price = prep["yes_price"]
    intent = prep["intent"]
    contracts = prep["contracts"]
    wend = prep["wend"]
    idem_key = prep["idem_key"]
    attempt = 0
    while True:
        attempt += 1
        ok, info = place_order_live(client, slug, intent,
                                    yes_price, contracts,
                                    idem_key)
        if not ok:
            log_line("ORDER FAILED %s %s %s @ %sc — %s"
                     % (coin, slug, side, fmt_cents(price), info))
            return None
        filled = info["filled"]
        if filled is None:
            log_line("ORDER SENT %s %s %s @ %sc — Polymarket US "
                     "order %s, but the answer did not say how "
                     "many contracts filled. NOT tracking a "
                     "position — check the Polymarket US app for "
                     "this order before trusting the book."
                     % (coin, slug, side, fmt_cents(price),
                        info["order_id"]))
            return None
        if filled > 0:
            return filled, info["order_id"], attempt
        secs_left = (wend - time.time()) if wend else 0
        if attempt >= HEAT_ATTEMPTS or secs_left < HEAT_MIN_LEFT:
            log_line("ORDER PLACED, NOTHING FILLED %s %s %s @ "
                     "%sc%s (YES-side price %s) — Polymarket US "
                     "order %s. %d attempt(s), every one "
                     "immediate-or-cancel and nothing at the "
                     "limit, so $0 was spent. No position opened."
                     % (coin, slug, side, fmt_cents(price),
                        bump_txt, fmt_price(yes_price),
                        info["order_id"], attempt))
            return None
        if kill_switch_on():
            log_line("HEAT halted %s %s — STOP.txt appeared "
                     "between attempts. No further orders."
                     % (coin, slug))
            return None
        log_line("HEAT re-attack %d/%d %s %s %s @ %sc — the "
                 "first look found nothing at the limit; %.0fs "
                 "left in the window, going again."
                 % (attempt + 1, HEAT_ATTEMPTS, coin, slug, side,
                    fmt_cents(price), secs_left))
        status_tick(note="heat re-attack")
        time.sleep(HEAT_GAP_S)


def first_strike(client, prep):
    """FIRST STRIKE (2026-11-28, Travell's order — 'run like
    the paper bot'): ONE immediate-or-cancel take at the
    pick's repriced limit (the live ask, capped) the moment
    the pick fires. The paper book books instantly at its
    price; this is the live bot taking the same shot at the
    same moment instead of resting a bid and watching the
    window run away from it. Returns (status, filled,
    order_id):
      "filled"  — filled > 0; the caller books it
      "zero"    — the exchange CONFIRMED nothing was bought;
                  the caller falls through to the resting bid
                  exactly as before (same idem key — the heat
                  loop already re-places on a confirmed zero)
      "unclear" — placement failed or the answer did not
                  say; the order may have landed, so the
                  caller places NOTHING else for this pick."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    ok, info = place_order_live(client, slug, prep["intent"],
                                prep["yes_price"],
                                prep["contracts"],
                                prep["idem_key"])
    if not ok:
        log_line("FIRST STRIKE unclear %s %s %s — the take "
                 "could not be placed clean (%s). Placing "
                 "nothing else for this pick — check the "
                 "Polymarket US app before trusting the book."
                 % (coin, slug, side, info))
        return "unclear", None, None
    filled = info["filled"]
    if filled is None:
        log_line("FIRST STRIKE unclear %s %s %s — order %s "
                 "was sent but the answer did not say how "
                 "many contracts filled. NOT placing anything "
                 "else for this pick — check the Polymarket US "
                 "app for this order."
                 % (coin, slug, side, info["order_id"]))
        return "unclear", None, info["order_id"]
    if filled > 0:
        log_line("FIRST STRIKE %s %s %s — took the market at "
                 "placement like the paper book: %s of %s "
                 "contracts filled at %sc (order %s)."
                 % (coin, slug, side, filled,
                    prep["contracts"],
                    fmt_cents(prep["limit_price"]),
                    info["order_id"]))
        return "filled", filled, info["order_id"]
    log_line("FIRST STRIKE %s %s %s — nothing at %sc right "
             "now (confirmed zero fill). Falling back to the "
             "resting bid for the rest of the window."
             % (coin, slug, side,
                fmt_cents(prep["limit_price"])))
    return "zero", 0, info["order_id"]


def execute_prepared(st, prep, client):
    """LIVE-mode tail of the old handle_signal for ONE prepared
    order, split out 2026-11-23: balance guard, then the
    resting-bid flow (which babysits this one order), then
    the heat fallback, then book the fill. Used by
    handle_signal directly, and by handle_signal_group when
    a same-window batch narrows to a single prepared pick."""
    # FILL FIX (2026-11-28): take the live market price up
    # to the cap BEFORE the balance guard, so every check
    # below runs on the price actually being paid. When the
    # price moved, the market-rules checks re-run on the new
    # price (tick + minimum size) before any order.
    _anchored = prep["limit_price"]
    if not reprice_to_market(prep):
        return
    if prep["limit_price"] != _anchored \
            and not apply_market_rules(client, prep):
        return
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["price"]
    limit_price = prep["limit_price"]
    bump_txt = prep["bump_txt"]
    yes_price = prep["yes_price"]
    intent = prep["intent"]
    contracts = prep["contracts"]
    cost = prep["cost"]
    wend = prep["wend"]
    idem_key = prep["idem_key"]
    balance, problem = buying_power_fast(client)
    if problem is not None:
        log_line("SKIP %s %s — balance check failed: %s No "
                 "order placed." % (coin, slug, problem))
        return
    st["last_bp"] = balance
    st["last_bp_ts"] = time.time()
    # MICRO SIZING (2026-11-30, Travell's order): under
    # MICRO_BP_USD buying power, size this order down to
    # what the balance covers BEFORE the fit test, and
    # run the fit on cost alone (fit_fee 0) — the modeled
    # fee is still computed below and still booked on a
    # fill; it just cannot block a micro order. At or
    # above the line, fit_fee is the fee itself and this
    # guard is exactly what it has always been.
    micro = balance < MICRO_BP_USD
    if micro:
        if not micro_resize(client, prep, balance):
            return
        contracts = prep["contracts"]
        cost = prep["cost"]
    fee = fee_estimate(contracts, limit_price)
    fit_fee = 0.0 if micro else fee
    if balance < cost + fit_fee:
        log_line("SKIP %s %s %s @ %sc — the account's buying "
                 "power is $%.2f, which does not cover the "
                 "$%.2f cost plus ~$%.2f modeled fee. No order. "
                 "The executor will not stretch past the "
                 "balance." % (coin, slug, side, fmt_cents(price),
                               balance, cost, fit_fee))
        return
    # FIRST STRIKE first (2026-11-28, Travell's order — run
    # like the paper bot): one IOC take at the repriced ask
    # the moment the pick fires. A confirmed zero falls
    # through to the RESTING BID below (2026-11-23: one GTC
    # order at the limit sits in the book for the whole
    # window and catches any dip to the limit); an unclear
    # strike places nothing else for this pick. Only if the
    # resting path is unavailable or its placement errors
    # does the signal fall back to the HEAT loop below.
    fs_status, fs_filled, fs_order = first_strike(client, prep)
    if fs_status == "filled":
        book_fill(st, prep, fs_filled, fs_order, 1, balance)
        return
    if fs_status == "unclear":
        return
    gtc_status, gtc_filled, gtc_order = resting_order_flow(
        client, coin, slug, side, price, limit_price, yes_price,
        intent, contracts, wend, idem_key, bump_txt)
    if gtc_status == "closed":
        return
    if gtc_status == "filled":
        book_fill(st, prep, gtc_filled, gtc_order, 1, balance)
        return
    result = run_heat_loop(st, prep, client)
    if result is not None:
        filled, order_id, attempt = result
        book_fill(st, prep, filled, order_id, attempt, balance)


def place_resting_order(client, prep):
    """Place ONE resting GTC order for a prepared pick — the
    placement head of resting_order_flow, mirrored for the
    multi-pick group flow (the group polls the orders itself,
    together, instead of babysitting them one at a time).
    Returns (status, filled, order_id):
      "filled"   — filled in full at placement
      "resting"  — live in the book; filled is what filled at
                   placement (0, a partial, or None if the
                   answer did not say)
      "fallback" — SDK unsupported, no window end, or the
                   placement errored; the caller runs the
                   heat loop for this pick, exactly as the
                   single-pick flow does
    The order is placed EXACTLY ONCE and never retried."""
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["price"]
    limit_price = prep["limit_price"]
    bump_txt = prep["bump_txt"]
    yes_price = prep["yes_price"]
    intent = prep["intent"]
    contracts = prep["contracts"]
    wend = prep["wend"]
    idem_key = prep["idem_key"]
    orders_api = getattr(client, "orders", None)
    if orders_api is None \
            or not hasattr(orders_api, "cancel") \
            or not hasattr(orders_api, "retrieve"):
        log_line("RESTING BID unavailable %s %s — this SDK "
                 "build has no order cancel/status support, "
                 "so no resting bid was placed. Falling back "
                 "to the heat attacks for this signal."
                 % (coin, slug))
        return "fallback", 0, None
    if wend is None:
        log_line("RESTING BID unavailable %s %s — the signal "
                 "carries no window end, so there is no "
                 "deadline to babysit a resting bid against. "
                 "Falling back to the heat attacks for this "
                 "signal." % (coin, slug))
        return "fallback", 0, None
    ok, info = place_order_live(client, slug, intent, yes_price,
                                contracts, idem_key,
                                tif=RESTING_TIF)
    if not ok:
        if str(info).startswith(ORDER_UNCLEAR_TAG):
            log_line("RESTING BID unclear %s %s %s @ %sc — "
                     "%s The placement may have landed, so "
                     "NO heat fallback runs for this pick — "
                     "check the Polymarket US app before "
                     "trusting the book."
                     % (coin, slug, side, fmt_cents(price),
                        info))
            return "unclear", 0, None
        log_line("RESTING BID failed %s %s %s @ %sc — %s "
                 "Falling back to the heat attacks for this "
                 "signal."
                 % (coin, slug, side, fmt_cents(price), info))
        return "fallback", 0, None
    order_id = info["order_id"]
    filled = info["filled"]
    if isinstance(filled, (int, float)) and filled >= contracts:
        return "filled", filled, order_id
    log_line("RESTING BID placed %s %s %s @ %sc%s (YES-side "
             "price %s) — Polymarket US order %s is live in "
             "the book at the limit: %s contracts, $%.2f max. "
             "It stays there until it fills, the window runs "
             "down to %ds left, or STOP.txt appears."
             % (coin, slug, side, fmt_cents(price), bump_txt,
                fmt_price(yes_price), order_id, contracts,
                round(contracts * limit_price, 4),
                RESTING_CANCEL_LEFT))
    return "resting", filled, order_id


def handle_signal_group(st, sigs, client):
    """MULTI-PICK WINDOW (2026-11-23, Travell's tap — the
    premium scout now books up to 3 picks per window and the
    stake dropped to $1): several NEW picks for the SAME
    window arrived in one poll. The single-pick handler
    cannot take them one at a time: its resting-bid flow
    babysits one order synchronously until the window runs
    down to RESTING_CANCEL_LEFT seconds, so picks 2-3 would
    only be reached with <15s left and skipped as stale.

    Group handling, in order:
      1. Every pick is prepared through the same validation,
         pricing and market-rules checks as a single signal
         (prepare_order + apply_market_rules). If only one
         pick survives preparation, it is handed to
         execute_prepared — the single-pick flow, unchanged.
      2. Placement: one buying-power read guards the whole
         group; each pick's cost + modeled fee is reserved
         against it as its order is placed, so the group can
         never commit more than the account covers. Placed
         orders (resting, filled, or heat-booked) consume
         MAX_OPEN slots as they go; a pick that arrives after
         the slots run out is skipped with the usual max-open
         line. Each pick gets ONE resting GTC order at its
         own tier-capped limit (place_resting_order). A pick
         whose GTC placement is unavailable or errors runs
         the IOC heat loop as its fallback — the only place
         heat applies, exactly as in the single-pick flow.
      3. Babysit as a group: every RESTING_POLL_S seconds,
         each live order gets ONE status read. A full fill
         books immediately; an exchange-ended order books
         its filled part or closes at $0; a FILLED report
         with no readable quantity is logged for a human app
         check and never re-placed. When the window runs
         down to RESTING_CANCEL_LEFT seconds (or STOP.txt
         appears), every still-live order is cancelled, with
         ONE final status read afterwards so a fill that
         raced the cancel is still booked; a cancel or final
         read that does not come back clean is logged for a
         human app check — never re-placed."""
    preps = []
    for sig in sigs:
        prep = prepare_order(st, sig)
        if prep is None:
            continue
        if not apply_market_rules(client, prep):
            continue
        preps.append(prep)
    if not preps:
        return
    if len(preps) == 1:
        execute_prepared(st, preps[0], client)
        return
    balance, problem = buying_power_fast(client)
    if problem is None:
        st["last_bp"] = balance
        st["last_bp_ts"] = time.time()
    if problem is not None:
        for prep in preps:
            log_line("SKIP %s %s — balance check failed: %s No "
                     "order placed." % (prep["coin"],
                                         prep["slug"], problem))
        return
    log_line("GROUP PICKS — %d picks share this window: one "
             "first strike each at the live ask, then a "
             "resting bid for any that miss, watched as a "
             "group (cancel at %ds left)."
             % (len(preps), RESTING_CANCEL_LEFT))
    slots = MAX_OPEN - len(st["open"])
    reserved = 0.0
    consumed = 0
    live = []
    for prep in preps:
        coin = prep["coin"]
        slug = prep["slug"]
        side = prep["side"]
        if consumed >= slots:
            log_line("SKIP %s %s — already at the max of %d "
                     "open position(s). No order."
                     % (coin, slug, MAX_OPEN))
            continue
        # FILL FIX (2026-11-28): reprice at the live ask
        # (up to the cap) BEFORE this pick's fee and
        # reservation math, and re-run the market-rules
        # checks when the price moved — same as the
        # single-pick flow.
        _anchored = prep["limit_price"]
        if not reprice_to_market(prep):
            continue
        if prep["limit_price"] != _anchored \
                and not apply_market_rules(client, prep):
            continue
        remaining = round(balance - reserved, 4)
        # MICRO SIZING (2026-11-30, Travell's order): same
        # rule as the single-pick guard — under
        # MICRO_BP_USD, size this pick down to what is
        # left of the balance after the picks placed
        # before it in this window, and fit on cost alone
        # (reservations below likewise reserve cost
        # alone; the modeled fee is still computed and
        # booked on fills). At or above the line,
        # fit_fee is the fee itself and nothing changes.
        micro = balance < MICRO_BP_USD
        if micro and not micro_resize(client, prep,
                                      remaining):
            continue
        fee = fee_estimate(prep["contracts"],
                           prep["limit_price"])
        fit_fee = 0.0 if micro else fee
        if remaining < prep["cost"] + fit_fee:
            log_line("SKIP %s %s %s @ %sc — the account's "
                     "buying power is $%.2f, which does not "
                     "cover the $%.2f cost plus ~$%.2f modeled "
                     "fee. No order. The executor will not "
                     "stretch past the balance."
                     % (coin, slug, side,
                        fmt_cents(prep["price"]), remaining,
                        prep["cost"], fit_fee))
            continue
        # FIRST STRIKE (2026-11-28, Travell's order — run
        # like the paper bot): one IOC take at the repriced
        # ask before this pick's resting bid. A confirmed
        # zero falls through to the resting bid below; an
        # unclear strike places nothing else for this pick.
        fs_status, fs_filled, fs_order = first_strike(client,
                                                      prep)
        if fs_status == "filled":
            book_fill(st, prep, fs_filled, fs_order, 1,
                      balance)
            consumed += 1
            reserved += prep["cost"] + fit_fee
            continue
        if fs_status == "unclear":
            consumed += 1
            reserved += prep["cost"] + fit_fee
            continue
        status, filled, order_id = place_resting_order(client,
                                                       prep)
        consumed += 1
        reserved += prep["cost"] + fit_fee
        if status == "filled":
            book_fill(st, prep, filled, order_id, 1, balance)
        elif status == "resting":
            last_cum = filled if isinstance(filled,
                                            (int, float)) else None
            live.append({"prep": prep, "order_id": order_id,
                         "last_cum": last_cum})
        elif status == "unclear":
            pass  # place_resting_order already logged it:
            # the placement may have landed, so NO heat
            # fallback runs for this pick.
        else:  # fallback — the heat loop, per pick, as before
            result = run_heat_loop(st, prep, client)
            if result is not None:
                hf, hoid, hattempt = result
                book_fill(st, prep, hf, hoid, hattempt, balance)
    while live:
        still = []
        for entry in live:
            prep = entry["prep"]
            order_id = entry["order_id"]
            coin = prep["coin"]
            slug = prep["slug"]
            side = prep["side"]
            contracts = prep["contracts"]
            cum, state = read_order_fill(client, order_id)
            if cum is not None:
                entry["last_cum"] = cum \
                    if entry["last_cum"] is None \
                    else max(entry["last_cum"], cum)
            last_cum = entry["last_cum"]
            if state in ("ORDER_STATE_REJECTED",
                         "ORDER_STATE_CANCELED",
                         "ORDER_STATE_EXPIRED"):
                if last_cum:
                    log_line("RESTING BID ended %s %s %s — "
                             "order %s closed by the exchange "
                             "(%s) with %s of %s contracts "
                             "filled. Booking the filled part "
                             "only."
                             % (coin, slug, side, order_id,
                                state, last_cum, contracts))
                    book_fill(st, prep, last_cum, order_id, 1,
                              balance)
                else:
                    log_line("RESTING BID ended %s %s %s — "
                             "order %s was closed by the "
                             "exchange (%s) before anything "
                             "filled. $0 spent. No position "
                             "opened."
                             % (coin, slug, side, order_id,
                                state))
                continue
            if last_cum is not None and last_cum >= contracts:
                book_fill(st, prep, last_cum, order_id, 1,
                          balance)
                continue
            if state == "ORDER_STATE_FILLED" \
                    and last_cum is None:
                log_line("RESTING BID unclear %s %s %s — order "
                         "%s reports FILLED but no filled "
                         "quantity could be read. NOT booking "
                         "a position — check the Polymarket US "
                         "app for this order before trusting "
                         "the book."
                         % (coin, slug, side, order_id))
                continue
            still.append(entry)
        live = still
        if not live:
            break
        stop_hit = kill_switch_on()
        secs_left = min(e["prep"]["wend"] for e in live) \
            - time.time()
        if stop_hit or secs_left <= RESTING_CANCEL_LEFT:
            reason = ("STOP.txt appeared" if stop_hit else
                      "the window is down to %ds left"
                      % int(secs_left))
            for entry in live:
                prep = entry["prep"]
                order_id = entry["order_id"]
                coin = prep["coin"]
                slug = prep["slug"]
                side = prep["side"]
                cancelled = cancel_order_live(client, order_id,
                                              slug)
                # ONE final status read: a fill may have raced
                # the cancel.
                cum2, state2 = read_order_fill(client, order_id)
                final = entry["last_cum"]
                if cum2 is not None:
                    final = cum2 if final is None \
                        else max(final, cum2)
                if final:
                    log_line("RESTING BID partial %s %s %s — "
                             "%s of %s contracts filled before "
                             "the cancel (%s). Booking the "
                             "filled part only."
                             % (coin, slug, side, final,
                                prep["contracts"], reason))
                    book_fill(st, prep, final, order_id, 1,
                              balance)
                elif not cancelled or state2 is None:
                    log_line("RESTING BID unclear %s %s %s — "
                             "order %s: the cancel or the "
                             "final status read did not come "
                             "back clean (%s), and no fill "
                             "could be confirmed. NOT booking "
                             "anything and NOT placing a "
                             "replacement — check the "
                             "Polymarket US app: if this order "
                             "is still live there, cancel it "
                             "by hand."
                             % (coin, slug, side, order_id,
                                reason))
                else:
                    log_line("RESTING BID cancelled %s %s %s "
                             "— order %s never filled; "
                             "cancelled because %s. $0 spent. "
                             "No position opened."
                             % (coin, slug, side, order_id,
                                reason))
            break
        stp_resting_tick()   # v5 (Item 1/4): LOG ONLY during the wait
        exits_during_wait_tick()
        if secs_left > RESTING_CANCEL_LEFT + 30:
            queue_drain_tick()
        status_tick(note="babysitting a resting bid")
        time.sleep(RESTING_POLL_S)


def handle_signal(st, sig, client, mode):
    prep = prepare_order(st, sig)
    if prep is None:
        return
    coin = prep["coin"]
    slug = prep["slug"]
    side = prep["side"]
    price = prep["price"]
    limit_price = prep["limit_price"]
    fair = prep["fair"]
    yes_price = prep["yes_price"]
    contracts = prep["contracts"]
    cost = prep["cost"]
    idem_key = prep["idem_key"]
    wend = prep["wend"]
    bump_txt = prep["bump_txt"]

    if mode == "DRY":
        # DRY MODE: write the would-be order down and STOP here.
        # The SDK / balance / order code is never entered.
        fee = fee_estimate(contracts, limit_price)
        pos = {"coin": coin, "market_slug": slug, "side": side,
               "price": price, "limit_price": limit_price,
               "fair": fair, "yes_price": yes_price,
               "contracts": contracts, "cost": cost, "fee": fee,
               "opened": now_ct().isoformat(), "day": today_ct(),
               "mode": "DRY", "idem": idem_key,
               "wstart": sig.get("wstart"), "wend": wend}
        st["open"].append(pos)
        st["totals"]["orders"] += 1
        save_state(st)
        log_line("WOULD BUY %s %s @ %sc%s (YES-side price %s) — "
                 "%d contracts, cost $%.2f, modeled fee $%.2f "
                 "(DRY mode, NO order placed, no network used) "
                 "| open %d/%d"
                 % (coin, side, fmt_cents(price), bump_txt,
                    fmt_price(yes_price),
                    contracts, cost, fee, len(st["open"]),
                    MAX_OPEN))
        return

    # ---------------- LIVE MODE — real money below ----------------
    if not apply_market_rules(client, prep):
        return
    execute_prepared(st, prep, client)

def handle_settle(st, entry):
    key = signal_key(entry)
    pos = None
    for p in st["open"]:
        if p["market_slug"] == entry.get("market_slug") \
                and p["coin"] == entry.get("coin"):
            pos = p
            break
    if pos is None:
        if key in st["acted_signals"]:
            log_line("SETTLE seen for %s %s, but no position is "
                     "open for it (skipped earlier, or the order "
                     "filled nothing) — nothing to close."
                     % (entry.get("coin"), entry.get("market_slug")))
        return
    st["open"].remove(pos)
    won = entry.get("result") == "WIN"
    # v3 (approved): a PUSH (proxy grade with close == open) is its
    # own outcome — NOT a loss. Bookkeeping P&L is the modeled entry
    # fee only. Official grades are 0/1 and never PUSH.
    push = str(entry.get("result", "")).upper() == "PUSH"
    cost = pos["cost"]
    fee = pos.get("fee", 0.0)
    # Bookkeeping note: graded from the SCOUT's settled entry,
    # which comes from the exchange's own /settlement endpoint.
    # A win pays $1 per contract; the modeled entry fee comes
    # off either way. Polymarket US's own settlement of the real
    # position is FINAL; if its numbers ever disagree with this
    # book, the exchange wins and the book gets corrected when
    # balances are reconciled by hand.
    pnl = round(pos["contracts"] * 1.0 - cost - fee, 2) if won \
        else round(-cost - fee, 2)
    if push:
        pnl = round(-fee, 2)
    day = today_ct()
    st["days"][day] = round(st["days"].get(day, 0.0) + pnl, 2)
    st["totals"]["closed"] += 1
    if push:
        st["totals"]["pushes"] = st["totals"].get("pushes", 0) + 1
    else:
        st["totals"]["wins" if won else "losses"] += 1
    st["totals"]["net"] = round(st["totals"]["net"] + pnl, 2)
    log_line("CLOSE %s %s @ %sc — %s. %s contracts, cost "
             "$%.2f, fee $%.2f, P&L %+.2f (%s bookkeeping) | "
             "totals: %d closed, net %+.2f | today (%s): %+.2f"
             % (pos["coin"], pos["side"], fmt_cents(pos["price"]),
                ("PUSH (fee-only P&L)" if push else
                 "WIN" if won else "LOSS")
                + (" [%s grade]" % entry.get("grade")
                   if entry.get("grade") else ""),
                pos["contracts"], cost,
                fee, pnl, pos.get("mode", "?"),
                st["totals"]["closed"], st["totals"]["net"], day,
                st["days"][day]))
    save_state(st)


# ============ v4 RECONCILE — STALE OPEN ROWS (item 6) ============
# On demand only:  py <this file> --reconcile [--preview]
# Reads each finished market's OFFICIAL settlement from the public
# gateway (GET /v1/markets/{slug}/settlement — the same read the
# vet grades with; no key, nothing signed, no order). Bookkeeping
# only; rows whose window has not ended (+ grace) are untouched.

_SLUG_WINDOWS = (("-5m-", 300), ("-15m-", 900), ("-1h-", 3600),
                 ("-60m-", 3600))


def _slug_window_secs(slug):
    s = str(slug or "")
    for tag, secs in _SLUG_WINDOWS:
        if tag in s:
            return secs
    return None


def _slug_start_epoch(slug):
    """Window START from a slug ending ...-YYYY-MM-DD-HHMMz (UTC),
    or None."""
    import re
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})z", str(slug))
    if not m:
        return None
    y, mo, d, h, mi = (int(x) for x in m.groups())
    try:
        return datetime(y, mo, d, h, mi, tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def row_window_end(pos):
    """(end_epoch, how) for an open row, or (None, why)."""
    for key in ("wend",):
        try:
            return float(pos.get(key)), "the row's wend"
        except (TypeError, ValueError):
            pass
    win = _slug_window_secs(pos.get("market_slug"))
    try:
        ws = float(pos.get("wstart"))
    except (TypeError, ValueError):
        ws = _slug_start_epoch(pos.get("market_slug"))
    if ws is not None and win is not None:
        return ws + win, "window start + %ds from the slug" % win
    return None, ("no wend, and the slug %r gives no start/length"
                  % pos.get("market_slug"))


def _public_settlement_get(slug):
    """(settlement 0/1 or None, problem)."""
    url = "%s/v1/markets/%s/settlement" % (PMUS_GATEWAY, slug)
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "pmus-executor-reconcile"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            d = json.loads(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        return None, "could not read the official settlement (%s)" % exc
    if isinstance(d, dict) and d.get("settlement") in (0, 1):
        return int(d["settlement"]), None
    return None, "the exchange has no settlement for it yet (%s)" % (
        str(d)[:120],)


_RECONCILE_FETCH = {"fn": _public_settlement_get}


def _executor_running():
    try:
        with open(STATUS_F, encoding="utf-8") as f:
            s = json.load(f)
        age = time.time() - float(s.get("heartbeat_ts") or 0)
        if age < 60 and "stopped" not in str(s.get("note", "")):
            return True, "its status file heartbeat is %d s old" % age
    except Exception:
        pass
    return False, ""


def reconcile_book(st, now=None, fetch=None):
    """Bookkeeping on the state dict. Returns [(action, name, text)]
    with action CLOSED, FLAGGED or LIVE."""
    now = time.time() if now is None else now
    fetch = fetch or _RECONCILE_FETCH["fn"]
    report = []
    for pos in list(st.get("open") or []):
        name = "%s %s %s (opened %s)" % (
            pos.get("coin", "?"), pos.get("side", "?"),
            pos.get("market_slug", "?"), pos.get("opened", "?"))
        end, how = row_window_end(pos)
        if end is None:
            report.append(("FLAGGED", name, "window end unknown: %s — "
                           "left open, check by hand" % how))
            continue
        if now < end + RECONCILE_GRACE_S:
            report.append(("LIVE", name, "window not over (+%ds grace)"
                           " — untouched" % RECONCILE_GRACE_S))
            continue
        slug = pos.get("market_slug")
        if not slug:
            report.append(("FLAGGED", name, "row has no market slug — "
                           "left open"))
            continue
        s, problem = fetch(slug)
        if s is None:
            report.append(("FLAGGED", name, problem + " — left open"))
            continue
        side = str(pos.get("side", ""))
        if side not in ("Up", "Down"):
            report.append(("FLAGGED", name, "row side %r is not Up/Down"
                           " — left open" % side))
            continue
        won = (s == 1) == (side == "Up")
        st["open"].remove(pos)
        day = datetime.fromtimestamp(end, CT).strftime("%Y-%m-%d")
        rec = {"coin": pos.get("coin"), "market_slug": slug,
               "side": side, "settlement": s, "won": won, "day": day,
               "reconciled_ct": now_ct().strftime("%Y-%m-%d %H:%M:%S CT")}
        try:
            cost = float(pos.get("cost"))
            contracts = float(pos.get("contracts"))
        except (TypeError, ValueError):
            cost = contracts = None
        if cost is None or contracts is None:
            rec["pnl"] = None
            text = ("official settlement=%d (Up %s); held %s -> %s. No "
                    "cost basis on the row, so NO P&L was booked (closed "
                    "so it stops counting as open; window end from %s)"
                    % (s, "won" if s == 1 else "lost", side,
                       "WIN" if won else "LOSS", how))
        else:
            fee = float(pos.get("fee") or 0.0)
            pnl = round(contracts - cost - fee, 2) if won \
                else round(-cost - fee, 2)
            rec["pnl"] = pnl
            st.setdefault("days", {})
            st["days"][day] = round(st["days"].get(day, 0.0) + pnl, 2)
            tot = st.setdefault("totals", {})
            tot["closed"] = tot.get("closed", 0) + 1
            tot["wins" if won else "losses"] = \
                tot.get("wins" if won else "losses", 0) + 1
            tot["net"] = round(tot.get("net", 0.0) + pnl, 2)
            text = ("official settlement=%d; held %s -> %s, %g contracts,"
                    " cost $%.2f, fee $%.2f, P&L %+.2f booked to %s (the "
                    "settle line's math; window end from %s)"
                    % (s, side, "WIN" if won else "LOSS", contracts, cost,
                       fee, pnl, day, how))
        st.setdefault("reconciled", []).append(rec)
        report.append(("CLOSED", name, text))
    return report


def reconcile_main(preview=False):
    running, why = _executor_running()
    if running and not preview:
        print("NOT RUN — the executor looks like it is running (%s). "
              "Stop it first: it keeps the book in memory and its next "
              "save would undo this pass. (--preview is always safe.)"
              % why)
        return 2
    if not os.path.exists(STATE_F):
        print("NOTHING TO DO — no state file at %s." % STATE_F)
        return 0
    with open(STATE_F, encoding="utf-8") as f:
        st = json.load(f)
    before = len(st.get("open") or [])
    report = reconcile_book(st)
    print("RECONCILE %s — %d open row(s) before." % (
        "PREVIEW (nothing written)" if preview else "RUN", before))
    for action, name, text in report:
        print("  %-7s %s — %s" % (action, name, text))
    after = len(st.get("open") or [])
    print("Open rows after: %d." % after)
    if preview or after == before:
        return 0
    backup = "%s.before-reconcile-%s.json" % (
        STATE_F, time.strftime("%Y%m%d-%H%M%S"))
    import shutil
    shutil.copyfile(STATE_F, backup)
    save_state(st)
    for action, name, text in report:
        if action != "LIVE":
            log_line("RECONCILE %s %s — %s" % (action, name, text))
    print("Saved. The old file was copied to %s." % backup)
    return 0


# ============================ MAIN ==================================

def read_scout_state():
    """Read the scout v2 state file. Returns the parsed dict or
    None if it is missing/unreadable this poll (the scout
    rewrites it atomically; a bad read just waits for the
    next poll)."""
    try:
        with open(SCOUT_STATE) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def read_vet_state():
    """Read the vet feed state file (vet_state.json, written
    by vet_signal.py in this folder). Returns the parsed
    dict or None if missing/unreadable this poll — a
    missing vet feed never stops the premium path."""
    try:
        with open(VET_STATE) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _process_source(st, source, client, mode):
    """VET FEED: run one extra signal source through the
    same fire/settle path the premium scout uses inline in
    the main loop (same batching, same handlers, same
    seen-key dedupe)."""
    new_sigs = []
    for sig in source.get("positions") or []:
        k = signal_key(sig)
        if k in st["seen_signals"]:
            continue
        st["seen_signals"].append(k)
        if _sit_skip(sig):
            continue
        new_sigs.append(sig)
    batches = []
    if mode == "LIVE" and len(new_sigs) > 1:
        by_window = {}
        for sig in new_sigs:
            wkey = sig.get("wstart")
            if wkey is None:
                wkey = sig.get("wend")
            if wkey not in by_window:
                by_window[wkey] = []
                batches.append(by_window[wkey])
            by_window[wkey].append(sig)
    else:
        batches = [[sig] for sig in new_sigs]
    for batch in batches:
        try:
            if len(batch) > 1:
                handle_signal_group(st, batch, client)
            else:
                handle_signal(st, batch[0], client, mode)
        except Exception as exc:
            log_line("PROBLEM handling one vet signal (%s) "
                     "— skipped it and kept watching." % exc)
        save_state(st)
    for entry in source.get("settled") or []:
        k = signal_key(entry)
        if k in st["seen_settles"]:
            continue
        st["seen_settles"].append(k)
        try:
            handle_settle(st, entry)
        except Exception as exc:
            log_line("PROBLEM handling one vet settle (%s) "
                     "— skipped it and kept watching." % exc)
        save_state(st)


def collect_new_signals(st, scout):
    """The main loop's new-call collection, verbatim: mark
    every fresh scout position seen (so nothing can ever
    fire twice), drop shuffle-sat lanes, return the rest.
    Shared by the main loop and the queue drain so both
    paths mark seen identically."""
    new_sigs = []
    for sig in scout.get("positions") or []:
        k = signal_key(sig)
        if k in st["seen_signals"]:
            continue
        st["seen_signals"].append(k)
        if _sit_skip(sig):
            continue
        new_sigs.append(sig)
    return new_sigs


def handle_new_signal_batches(st, client, mode, new_sigs,
                              allow_groups):
    """The main loop's dispatch, verbatim: in LIVE mode,
    same-window picks batch into handle_signal_group (all
    resting bids placed first, watched together); anything
    else goes one at a time through handle_signal. The
    queue drain passes allow_groups=False — a pick handled
    mid-wait always goes one at a time, so it can never
    start a second group watch behind the first."""
    # MULTI-PICK (2026-11-23): in LIVE mode, new
    # picks that share one window are batched into
    # handle_signal_group — every resting bid is
    # placed first, then the orders are watched
    # together (the single-pick handler babysits
    # one order at a time, which would leave picks
    # 2-3 to go stale). DRY mode books instantly
    # per signal, so it keeps one-by-one batches.
    batches = []
    if allow_groups and mode == "LIVE" and len(new_sigs) > 1:
        by_window = {}
        for sig in new_sigs:
            wkey = sig.get("wstart")
            if wkey is None:
                wkey = sig.get("wend")
            if wkey not in by_window:
                by_window[wkey] = []
                batches.append(by_window[wkey])
            by_window[wkey].append(sig)
    else:
        batches = [[sig] for sig in new_sigs]
    for batch in batches:
        try:
            if len(batch) > 1:
                handle_signal_group(st, batch, client)
            else:
                handle_signal(st, batch[0], client, mode)
        except Exception as exc:
            log_line("PROBLEM handling one scout "
                     "signal (%s) — skipped it and "
                     "kept watching." % exc)
        save_state(st)


def main():
    cfg = load_config()
    mode = str(cfg.get("MODE", "DRY")).upper()
    if mode not in ("DRY", "LIVE"):
        print("PROBLEM: MODE in pmus_config.txt is %r, and the "
              "only allowed values are DRY and LIVE.\n"
              "  File: %s\n"
              "  Fix MODE (with Orion) and start again."
              % (cfg.get("MODE"), CONFIG_F), flush=True)
        raise SystemExit(1)
    config_missing = not os.path.exists(CONFIG_F)
    client = None
    key_note = "no key loaded"
    if mode == "LIVE":
        # Load the key BEFORE anything else: a broken key setup
        # = print what's missing and exit, per design.
        client = load_live_client(cfg)
        key_note = "live key loaded (Key ID ...%s)" \
            % cfg.get("KEY_ID", "")[-4:]
    st = load_state()
    _STATUS_CTX["st"] = st
    _STATUS_CTX["mode"] = mode
    status_tick(note="starting", force=True)
    scout = read_scout_state()
    if scout is None and read_vet_state() is not None:
        # v3 (approved): the premium scout is retired; vet_signal.py
        # is the feed. Start on the vet feed alone.
        _SCOUT_BASELINE["needed"] = True
        log_line("NOTE — the retired premium scout's state file was "
                 "not found (%s). Starting on the vet feed "
                 "(vet_state.json) alone. If that scout file ever "
                 "appears, its existing entries are marked seen and "
                 "never backfilled." % os.path.abspath(SCOUT_STATE))
        scout = {"positions": [], "settled": []}
    if scout is None:
        print("PROBLEM: I cannot read the scout v2's state "
              "file.\n"
              "  Looked for: %s\n"
              "  What to check: the Polymarket US scout v2 "
              "writes that file while it runs. Make sure the "
              "scout is running and the file exists there.\n"
              "  v3: the executor also starts on vet_state.json "
              "alone — neither file was found, so there is nothing "
              "to watch yet. Start vet_signal.py in this folder "
              "first." % os.path.abspath(SCOUT_STATE), flush=True)
        raise SystemExit(1)
    # Tail-from-EOF equivalent: everything the scout has already
    # booked or settled is history — mark it seen, never act on
    # it. Only signals booked AFTER this moment are live input.
    hist_pos = scout.get("positions") or []
    hist_set = scout.get("settled") or []
    for p in hist_pos:
        k = signal_key(p)
        if k not in st["seen_signals"]:
            st["seen_signals"].append(k)
    for s in hist_set:
        k = signal_key(s)
        if k not in st["seen_signals"]:
            st["seen_signals"].append(k)
        if k not in st["seen_settles"]:
            st["seen_settles"].append(k)
    save_state(st)
    # VET FEED startup: same tail-from-EOF rule — everything
    # the vet already booked or settled is history.
    vet0 = read_vet_state()
    vet_hist = 0
    if vet0 is not None:
        for p in vet0.get("positions") or []:
            k = signal_key(p)
            if k not in st["seen_signals"]:
                st["seen_signals"].append(k)
                vet_hist += 1
        for s in vet0.get("settled") or []:
            k = signal_key(s)
            if k not in st["seen_signals"]:
                st["seen_signals"].append(k)
                vet_hist += 1
            if k not in st["seen_settles"]:
                st["seen_settles"].append(k)
        save_state(st)
    if vet0 is not None:
        log_line("VET FEED ON — this executor also fires the "
                 "VET's BTC 5-minute calls from %s (%d old "
                 "vet signal(s) marked seen — never "
                 "backfilled). The hot paper book drives "
                 "live." % (os.path.abspath(VET_STATE), vet_hist))
    else:
        log_line("VET FEED — vet_state.json not found yet; "
                 "premium scout only until vet_signal.py "
                 "runs in this folder.")
    if mode == "LIVE":
        log_line("executor start — *** LIVE MODE: REAL MONEY "
                 "*** Watching the scout v2 state file %s "
                 "(%d old signal(s) marked seen — never "
                 "backfilled). Coins: %s. Build-up stake "
                 "(balance ladder, top step $%.2f), max %d "
                 "open, NO daily loss stop. Kill switch: "
                 "STOP.txt in this folder. Key: %s."
                 % (os.path.abspath(SCOUT_STATE),
                    len(hist_pos) + len(hist_set),
                    ", ".join(LANES), STAKE_USD, MAX_OPEN,
                    key_note))
        log_line("NOTE — the official polymarket-us SDK "
                 "(v2.4.1) cannot send Idempotency-Key headers; "
                 "protection is place-exactly-once: order POSTs "
                 "are never retried by the SDK or by this "
                 "executor.")
        balance, problem = prestage_buying_power(client)
        if problem is None:
            st["last_bp"] = balance
            st["last_bp_ts"] = time.time()
        if problem is not None:
            if "401" in problem:
                print("PROBLEM: Polymarket US rejected the "
                      "login check at startup.\n  %s\n  The Key "
                      "ID or the secret file is wrong. Fix "
                      "pmus_config.txt WITH Orion and start "
                      "again." % problem, flush=True)
                raise SystemExit(1)
            log_line("WARNING — startup balance check failed: "
                     "%s Staying alive; each signal will "
                     "re-check buying power before any order."
                     % problem)
        else:
            log_line("Startup balance check OK — buying power "
                     "is $%.2f." % balance)
    else:
        extra = " (no pmus_config.txt found — DRY is the " \
                "default, and no live order is possible " \
                "without one)" if config_missing else ""
        log_line("executor start — DRY MODE (no real orders, no "
                 "network, no key needed)%s. Watching the scout "
                 "v2 state file %s (%d old signal(s) marked "
                 "seen — never backfilled). Coins: %s. Stake "
                 "$%.2f, max %d open, NO daily loss stop."
                 % (extra, os.path.abspath(SCOUT_STATE),
                    len(hist_pos) + len(hist_set),
                    ", ".join(LANES), STAKE_USD, MAX_OPEN))
    log_line("FILL FIX ON — every order first reads the LIVE "
             "ask and takes the market price now, up to the "
             "tier cap (%.0fc base, or fair minus %.0fc up to "
             "the %.0fc ceiling at %.0f%%+ model); sizing runs "
             "off the price actually taken, so the stake "
             "still caps the loss. The scout-price anchor "
             "remains only when the live book cannot be "
             "read. If that line is missing, this is the OLD "
             "file — stop it and check the filename."
             % (PRICE_CAP * 100, TIER_HAIRCUT * 100,
                TIER_CEILING * 100, TIER_FLOOR * 100))
    log_line("TICK SNAP ON — an off-tick price (the vet's "
             "half-cent calls, e.g. 0.475) snaps to the "
             "nearest cent instead of skipping, so vet calls "
             "can actually fire. If that line is missing, "
             "this is the OLD file — stop it and check the "
             "filename.")
    log_line("Heat ON — a confirmed-empty order re-attacks up "
             "to %d total tries while the window still has "
             "%d+ seconds left; an unclear answer is never "
             "re-placed." % (HEAT_ATTEMPTS, HEAT_MIN_LEFT))
    log_line("Resting bids ON — each live signal first places "
             "ONE resting GTC order at the limit and babysits "
             "it (status read every %ds; the unfilled rest is "
             "cancelled at %ds left or on STOP.txt). The heat "
             "attacks run only if the resting bid cannot be "
             "placed." % (RESTING_POLL_S, RESTING_CANCEL_LEFT))
    log_line("MICRO SIZING ON — BUILD-UP RULE (2026-11-30, "
             "Travell's order): under $%.2f buying power "
             "the executor sizes down to what the balance "
             "covers, one contract minimum when one contract "
             "fits; the micro fit runs on cost alone (the "
             "modeled fee is still computed and logged) and "
             "a market's own minimum trade size is still "
             "honored. At or above $%.2f the balance ladder "
             "sizes exactly as before."
             % (MICRO_BP_USD, MICRO_BP_USD))
    log_line("EXITS ON — TAKE PROFIT at double the entry "
             "capped at 90c, STOP LOSS at two-thirds of the "
             "entry, BAILOUT at the bid when under water "
             "inside 45 seconds left (pair 2026-12-02; "
             "bailout 2026-12-03, Travell's order; checked "
             "every 3s per position; EXIT SLIP 3c under the bid "
             "on STOP LOSS and BAILOUT sells so they fill "
             "instead of chasing the book): a winner is "
             "banked at "
             "the target and a loser is cut at the line — no "
             "more riding either way to zero. If that line "
             "is missing, this is the OLD file — stop it "
             "and check the filename.")
    log_line("RIDE OUT ON — the exit pair above is DISABLED "
             "(Travell's order, 2026-12-03): no take profit, "
             "no stop loss, no bailout. Every position rides "
             "to settlement, exactly like the paper book. If "
             "that line is missing, this is the OLD file — "
             "stop it and check the filename.")
    if P1_GATE_ENABLED:
        log_line("P1 GATE ON — every buy is checked at the "
                 "price actually paid: if the take price plus "
                 "the taker fee runs past the model's fair "
                 "value for the side, the pick is SKIPPED "
                 "(logged as P1 GATE and written to "
                 "p1_shadow_pmus.csv). The bot never pays more "
                 "than the model says a call is worth. If that "
                 "line is missing, this is the OLD file — stop "
                 "it and check the filename.")
    else:
        log_line("P1 GATE OFF — PARITY BUILD (Travell's "
                 "order, 2026-12-09: make it like the "
                 "paper): the fill-price edge re-check is "
                 "DISABLED, so no take is ever skipped by "
                 "the gate. Every scout call for a live "
                 "lane is taken exactly as the paper book "
                 "takes it. If that line is missing, this "
                 "is the OLD file — stop it and check the "
                 "filename.")
    log_line("DOUBLE-BUY GUARD ON — a placement whose "
             "request may have landed is treated as "
             "UNCLEAR everywhere: no heat fallback after "
             "it, no blind re-sell after it, and a zero "
             "fill read only counts as confirmed when the "
             "order has reached a final state. If that "
             "line is missing, this is the OLD file — "
             "stop it and check the filename.")
    log_line("QUEUE DRAIN ON — while a resting bid is "
             "being babysat, the executor keeps working: "
             "the real exit watch runs on every poll and "
             "new calls are handled the moment they land "
             "(logged as QUEUE DRAIN) instead of rotting "
             "behind the wait — that backlog was the "
             "128-second lag. A call handled mid-wait takes "
             "the instant heat path, never a second "
             "babysit. If that line is missing, this is "
             "the OLD file — stop it and check the "
             "filename.")
    log_line("SHUFFLE HOOK ON — lanes listed in "
             "sit_lanes.txt beside this executor are sat out "
             "automatically (the file is re-read every ~20s, "
             "no restart needed). Sitting now: %s."
             % (", ".join(sorted(sit_lane_set())) or "none"))
    if st["open"]:
        log_line("Resumed with %d position(s) still open from "
                 "before." % len(st["open"]))
    def _drain_during_wait():
        scout2 = read_scout_state()
        if scout2 is None:
            return
        sigs2 = collect_new_signals(st, scout2)
        if not sigs2:
            return
        log_line("QUEUE DRAIN — %d new call(s) arrived "
                 "during a resting-bid wait; handling "
                 "them NOW instead of after it."
                 % len(sigs2))
        handle_new_signal_batches(st, client, mode, sigs2,
                                  False)
    register_drain(_drain_during_wait)
    warned_stale = set()
    while True:
        try:
            scout = read_scout_state()
            if scout is not None and _SCOUT_BASELINE["needed"]:
                # v3: the scout file appeared after a vet-only start.
                # Same tail-from-EOF rule as startup: everything
                # already in it is history, never acted on.
                _SCOUT_BASELINE["needed"] = False
                n_hist = 0
                for p in (scout.get("positions") or []) + \
                        (scout.get("settled") or []):
                    k = signal_key(p)
                    if k not in st["seen_signals"]:
                        st["seen_signals"].append(k)
                        n_hist += 1
                for s in scout.get("settled") or []:
                    k = signal_key(s)
                    if k not in st["seen_settles"]:
                        st["seen_settles"].append(k)
                save_state(st)
                log_line("NOTE — the premium scout's state file "
                         "appeared (%s); %d old entr%s marked seen, "
                         "never backfilled." % (
                             os.path.abspath(SCOUT_STATE), n_hist,
                             "y" if n_hist == 1 else "ies"))
            if scout is not None:
                new_sigs = collect_new_signals(st, scout)
                handle_new_signal_batches(st, client, mode,
                                          new_sigs, True)
                for entry in scout.get("settled") or []:
                    k = signal_key(entry)
                    if k in st["seen_settles"]:
                        continue
                    st["seen_settles"].append(k)
                    try:
                        handle_settle(st, entry)
                    except Exception as exc:
                        log_line("PROBLEM handling one settle "
                                 "(%s) — skipped it and kept "
                                 "watching." % exc)
                    save_state(st)
                # Safety net: an open position whose scout
                # entry vanished without a settle line.
                scout_slugs = set(
                    p.get("market_slug")
                    for p in scout.get("positions") or [])
                for p in list(st["open"]):
                    if p["market_slug"] in scout_slugs:
                        continue
                    if p.get("wend") and time.time() \
                            > p["wend"] + 600 \
                            and p["market_slug"] not in warned_stale:
                        warned_stale.add(p["market_slug"])
                        log_line("WARNING — %s %s window closed "
                                 "10+ minutes ago and the scout "
                                 "shows no settle line for it. "
                                 "The position stays on this "
                                 "book until checked by hand "
                                 "against the Polymarket US app."
                                 % (p["coin"], p["market_slug"]))
            vet = read_vet_state()
            feed_watch(vet)
            if vet is not None:
                _process_source(st, vet, client, mode)
            prune_seen(st, (scout, vet))
            if mode == "LIVE" and client is not None and \
                    time.time() - _BP_STAGE["ts"] > \
                    PRESTAGE_REFRESH_S:
                prestage_buying_power(client)
            if mode == "LIVE" and client is not None:
                exits_watch(st, client)
            status_tick()
            time.sleep(POLL_SECONDS)
        except KeyboardInterrupt:
            log_line("executor stopped by hand (Ctrl-C). %d "
                     "position(s) left open in the state file."
                     % len(st["open"]))
            save_state(st)
            status_tick(note="stopped by hand", force=True)
            return
        except Exception as exc:
            # Dec 2 review: only Ctrl-C was caught here, so any
            # other surprise (a log write, a bad record) killed
            # the executor with open positions unwatched. Now it
            # is written down in plain words and the loop goes on.
            try:
                _note_once_per("mainloop:" + type(exc).__name__, 60,
                               "PROBLEM in the main loop (%s: %s) — "
                               "nothing was retried blind; kept "
                               "watching."
                               % (type(exc).__name__, str(exc)[:200]))
            except Exception:
                pass
            try:
                save_state(st)
            except Exception:
                pass
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    if "--reconcile" in sys.argv:
        raise SystemExit(reconcile_main(preview="--preview" in sys.argv))
    main()
