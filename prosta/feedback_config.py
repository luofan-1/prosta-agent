"""Tunable parameters for the teaching/feedback system.

All magic numbers used by ``feedback.judge()``, guidance decisions and
``tools.record_attempt()`` live here. Edit this file to adjust the rules;
no other module should hard-code feedback parameters.
"""

# ----- mastery state -----
INITIAL_MASTERY = 50.0
MASTERY_MIN = 0.0
MASTERY_MAX = 100.0

# ----- question difficulty -----
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5
DIFFICULTIES = (1, 2, 3, 4, 5)

# target_difficulty = clip(round(BASE + (S - S_OFFSET) / S_SPAN), MIN, MAX)
TARGET_DIFF_BASE = 3.0
TARGET_DIFF_S_OFFSET = 50.0
TARGET_DIFF_S_SPAN = 16.0

# per-difficulty tables (d = 1..5)
# T_REF: reference thinking time in seconds
T_REF = {1: 45, 2: 75, 3: 180, 4: 300, 5: 450}
# G: base gain when correct; L: base loss when failed
GAIN = {1: 1.0, 2: 1.5, 3: 2.5, 4: 3.5, 5: 5.0}
LOSS = {1: 4.0, 2: 3.0, 3: 2.0, 4: 1.0, 5: 0.5}

# ----- success probability estimate -----
# p = sigmoid((S - P_S_OFFSET) / P_S_SCALE - P_D_WEIGHT * (d - P_D_CENTER))
P_S_OFFSET = 50.0
P_S_SCALE = 20.0
P_D_WEIGHT = 0.8
P_D_CENTER = 3

# ----- guidance decision thresholds -----
TIMEOUT_RATIO = 1.5      # t >= TIMEOUT_RATIO * T_ref: timeout
ENGAGE_RATIO = 0.6       # t >= ENGAGE_RATIO * T_ref: enough thinking -> give_answer
MIN_THINK_RATIO = 0.5    # min_think = MIN_THINK_RATIO * T_ref after hints
HARD_D_MIN = 4           # d >= HARD_D_MIN and p < HARD_P_BELOW -> key_steps
HARD_P_BELOW = 0.25
EASY_D_MAX = 2           # d <= EASY_D_MAX and p >= EASY_P_AT_LEAST -> minimal_hint
EASY_P_AT_LEAST = 0.6
MEDIUM_D_MIN = 3         # MEDIUM_D_MIN <= d <= MEDIUM_D_MAX and p >= MEDIUM_P_AT_LEAST -> step_hints
MEDIUM_D_MAX = 4
MEDIUM_P_AT_LEAST = 0.3

# ----- hints -----
MAX_HINTS = 3            # max hints per problem
HINT_PENALTY = 0.5       # S points lost per new hint (not scaled by eta)

# ----- mastery update -----
# eta = clip(1 / (1 + n / ETA_N_DIVISOR), ETA_MIN, ETA_MAX)
ETA_N_DIVISOR = 15.0
ETA_MIN = 0.35
ETA_MAX = 1.0
MAX_DELTA = 8.0          # cap on |outcome delta| before multiplying by eta

# correct answer multipliers: delta = G * c_t * c_h * c_s * c_rep
FAST_RATIO = 0.4         # t < FAST_RATIO * T_ref counts as suspiciously fast
FAST_FACTOR = 0.6        # c_t when suspiciously fast (otherwise 1.0)
HINT_FACTOR_BASE = 0.7   # c_h = HINT_FACTOR_BASE ** hints
LOW_MASTERY_BONUS = 0.8  # c_s = 1 + LOW_MASTERY_BONUS * (1 - S/100)
REPEATED_CORRECT_FACTOR = 0.2  # c_rep for repeated problems

# failure multipliers: delta = L * c_f * c_s_minus * c_r
FAILURE_FACTOR = {
    "wrong": 0.5,
    "answer": 1.0,
    "timeout_answer": 0.7,
}
HIGH_MASTERY_PENALTY_BASE = 0.5   # c_s_minus = BASE + GAIN * S/100
HIGH_MASTERY_PENALTY_GAIN = 0.8
REPEATED_FAILURE_FACTOR = 0.3     # c_r for repeated problems

# ----- outcomes / repeated detection -----
VALID_OUTCOMES = ("correct", "wrong", "answer", "timeout_answer")
REPEATED_WINDOW_SECONDS = 600  # same-section repeat window in record_attempt
