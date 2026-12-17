import math

from . import feedback_config as cfg


def judge(
    S,
    n,
    d=None,
    *,
    outcome=None,
    t=0.0,
    hints=0,
    new_hints=None,
    repeated=False,
    ask=False,
    insist=False,
    stalled=False,
):
    """Single decision function for feedback_system.md.

    d=None: returns target_difficulty for current mastery.
    outcome=None: guidance mode -> returns next tutoring action.
    outcome given: update mode -> returns updated mastery values.
    All tunable numbers come from feedback_config.py.
    """
    S = max(cfg.MASTERY_MIN, min(cfg.MASTERY_MAX, float(S)))
    n = int(n)
    hints = max(0, min(int(hints), cfg.MAX_HINTS))

    target_difficulty = max(
        cfg.MIN_DIFFICULTY,
        min(
            cfg.MAX_DIFFICULTY,
            round(
                cfg.TARGET_DIFF_BASE
                + (S - cfg.TARGET_DIFF_S_OFFSET) / cfg.TARGET_DIFF_S_SPAN
            ),
        ),
    )
    if d is None:
        return {"S": round(S, 2), "n": n, "target_difficulty": target_difficulty}

    if not isinstance(d, int) or isinstance(d, bool) or d not in cfg.DIFFICULTIES:
        raise ValueError("difficulty must be an integer 1-5")

    T_ref = cfg.T_REF[d]
    G = cfg.GAIN[d]
    L = cfg.LOSS[d]
    p = 1 / (
        1
        + math.exp(
            -(
                (S - cfg.P_S_OFFSET) / cfg.P_S_SCALE
                - cfg.P_D_WEIGHT * (d - cfg.P_D_CENTER)
            )
        )
    )

    if outcome is None:
        base = {
            "p": round(p, 3),
            "T_ref": T_ref,
            "target_difficulty": target_difficulty,
        }
        if insist:
            return {**base, "action": "give_answer", "min_think": 0, "reason": "insist"}
        if not ask:
            return {
                **base,
                "action": "let_try",
                "min_think": 0,
                "reason": "no_help_request",
            }
        if t >= cfg.TIMEOUT_RATIO * T_ref:
            if stalled:
                return {
                    **base,
                    "action": "give_answer",
                    "min_think": 0,
                    "reason": "timeout",
                }
            return {
                **base,
                "action": "key_steps",
                "min_think": round(cfg.MIN_THINK_RATIO * T_ref),
                "reason": "timeout_hint",
            }
        if t >= cfg.ENGAGE_RATIO * T_ref:
            return {
                **base,
                "action": "give_answer",
                "min_think": 0,
                "reason": "enough_think",
            }
        if d >= cfg.HARD_D_MIN and p < cfg.HARD_P_BELOW:
            return {**base, "action": "key_steps", "min_think": 0, "reason": "too_hard"}
        if d <= cfg.EASY_D_MAX and p >= cfg.EASY_P_AT_LEAST:
            return {
                **base,
                "action": "minimal_hint",
                "min_think": round(cfg.MIN_THINK_RATIO * T_ref),
                "reason": "easy_should_try",
            }
        if (
            cfg.MEDIUM_D_MIN <= d <= cfg.MEDIUM_D_MAX
            and p >= cfg.MEDIUM_P_AT_LEAST
        ):
            return {**base, "action": "step_hints", "min_think": 0, "reason": "medium"}
        return {
            **base,
            "action": "minimal_hint",
            "min_think": round(cfg.MIN_THINK_RATIO * T_ref),
            "reason": "default",
        }

    if outcome not in cfg.VALID_OUTCOMES:
        raise ValueError(f"invalid outcome: {outcome}")

    if new_hints is None:
        new_hints = hints
    new_hints = max(0, min(int(new_hints), hints))
    hint_penalty = min(S, cfg.HINT_PENALTY * new_hints)
    S1 = S - hint_penalty
    eta = max(cfg.ETA_MIN, min(cfg.ETA_MAX, 1 / (1 + n / cfg.ETA_N_DIVISOR)))

    if outcome == "correct":
        c_t = cfg.FAST_FACTOR if t < cfg.FAST_RATIO * T_ref else 1.0
        c_h = cfg.HINT_FACTOR_BASE ** hints
        c_s = 1 + cfg.LOW_MASTERY_BONUS * (1 - S1 / cfg.MASTERY_MAX)
        c_rep = cfg.REPEATED_CORRECT_FACTOR if repeated else 1.0
        delta = min(cfg.MAX_DELTA, G * c_t * c_h * c_s * c_rep)
        S2 = min(cfg.MASTERY_MAX, S1 + eta * delta)
    else:
        c_f = cfg.FAILURE_FACTOR[outcome]
        c_s = (
            cfg.HIGH_MASTERY_PENALTY_BASE
            + cfg.HIGH_MASTERY_PENALTY_GAIN * S1 / cfg.MASTERY_MAX
        )
        c_r = cfg.REPEATED_FAILURE_FACTOR if repeated else 1.0
        delta = min(cfg.MAX_DELTA, L * c_f * c_s * c_r)
        S2 = max(cfg.MASTERY_MIN, S1 - eta * delta)

    return {
        "p": round(p, 3),
        "T_ref": T_ref,
        "target_difficulty": target_difficulty,
        "outcome": outcome,
        "S_before": round(S, 2),
        "hint_penalty": round(S - S1, 2),
        "outcome_delta": round(S2 - S1, 2),
        "S_after": round(S2, 2),
        "n_after": n + 1,
        "repeated": bool(repeated),
    }
