# Short-form evidence fields implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Preserve the verified native short-form type and observed duration in Mineirador output without allowing long YouTube watch URLs into benchmarks or transcription.

**Architecture:** Keep the existing strict platform-native URL gate in `public_link`. Add normalized `format` and nullable `durationSeconds` fields to each accepted record; parse numeric duration or ISO-8601 metadata, leaving missing values null.

**Tech Stack:** Python 3.12, unittest, GitHub Actions.

**Spec:** User-provided Radar rule, “Regra de fonte para Growth e Mineirador” (2026-12-26).

## Global Constraints
- Accept YouTube only through `/shorts/{id}`; never infer Shorts from watch URL, duration, or vertical layout.
- Accept Instagram only through `/reel/{id}`; TikTok only through native `/@handle/video/{id}` links.
- Preserve missing duration and metrics as null; never convert missing data to zero.
- Keep current ranking thresholds, rights, budgets, schedule, and queue unchanged.

## Review Focus
- YouTube watch URL with a short duration remains excluded.
- Missing duration remains null.
- ISO-8601 hours/minutes/seconds parse correctly.
- Platform and native format remain explicit and deduplicated by platform plus ID.

---

### Task 1: Add short-form evidence fields

**Files:**
- Modify: `scripts/clip_agents.py`
- Test: `tests/test_clip_agents_short_sources.py`

**Interfaces:**
- Consumes: Existing `public_link(url)` tuple and source metadata.
- Produces: `format` and nullable `durationSeconds` on every Mineirador result.

- [x] Write regression tests for numeric/ISO duration and missing duration.
- [x] Verify tests fail against current output because evidence fields are absent.
- [x] Add duration normalization and explicit format labels.
- [x] Run the workflow's short-source unit test and full workflow validation (run 51944698919 succeeded).
- [x] Review the resulting diff and workflow outcome; add the archive renderer to workflow path filters so renderer changes trigger the archive pipeline.
