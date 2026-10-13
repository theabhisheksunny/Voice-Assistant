# Baby Voice Assistant — Audit, Roadmap & Next Architecture

A codebase-aware strategic review: feature audit, recommended features, a KIRO
implementation prompt for the next phase, the next architecture (memory, local
LLM, multi-step execution, extensible skills), a testing roadmap, and a
production-readiness assessment.

Status baseline at time of writing: 160 passing tests, 3 opt-in skipped, ruff
clean. Core governance (policy, risk tiers, HITL, consent, locks), outcome
verification (VERIFIED/FAILED/UNKNOWN/NOT_APPLICABLE), safe recovery, dynamic
app discovery (Start Menu + Desktop + UWP), lightweight metrics, and a hardened
compound-command planner are implemented and verified.

---

## 1. Feature-Set Audit — Gaps, Weaknesses, Reliability Risks

### 1.1 Intelligence & understanding
- **No real NLU.** Routing is a large keyword cascade (`legacy_process`) plus a
  conservative rule-based planner. It cannot handle paraphrase, synonyms, or
  intent it was not explicitly coded for. Anything unmatched falls to a web
  search.
- **No conversational memory in use.** `ContextManager.turn_history` records up
  to 50 turns and `UserMemory` persists preferences, but **nothing consumes
  turn history** for follow-ups ("open it", "do that again", "and the second
  one"). Context is captured, not used.
- **No entity/slot resolution.** Compound commands pass raw text segments; there
  is no structured extraction of app names, song titles, durations, etc. beyond
  per-capability regex.
- **Clarification is shallow.** Only a hard-coded set of bare verbs triggers a
  follow-up prompt; low-STT-confidence transcripts are not challenged.

### 1.2 Reliability risks
- **Spotify desktop automation is brittle.** Screenshot-based green-play-button
  detection, pixel heuristics, and `pywinauto` UI walking break with Spotify UI
  updates, themes, DPI scaling, and multi-monitor layouts. Highest-churn code.
- **Media state is peak-audio-based.** `get_active_media_source` infers "playing"
  from audio peak, so paused-vs-silent is ambiguous (verification correctly
  returns UNKNOWN, but the user experience is a guess).
- **COM instability under load.** pycaw + WMI COM objects can fault when exercised
  rapidly in one process (already seen in tests; brightness real-system test is
  opt-in for this reason).
- **Passive full STT is expensive and false-trigger-prone.** Running full
  recognition continuously (instead of a dedicated wake-word engine) wastes CPU
  and risks spurious wakes/misses.
- **Single global mic.** Audio gestures and wake-word recognition contend for the
  same device (gestures are disabled by default for this reason).
- **Python 3.13 breakage.** `SpeechRecognition` imports removed stdlib modules
  (`aifc`/`audioop`); the project is pinned to 3.10–3.12.

### 1.3 Security & privacy
- **No at-rest protection for notes/preferences/audit.** Plaintext files under
  the persist dir.
- **Consent is coarse.** Boolean per-capability+scope; no expiry, no per-session
  revalidation, no rate limiting of sensitive actions.
- **`type_text` can paste anywhere focused.** No guard against typing into a
  sensitive field; relies on redaction only in the audit log, not at execution.
- **No authentication for the typed-command surface** beyond requiring explicit
  `--execute`.
- **Web/knowledge calls leak queries** to Google/YouTube/Wikipedia/wttr.in with a
  generic UA; acceptable but undocumented from a privacy standpoint.

### 1.4 Coverage & UX gaps
- No calendar, reminders-with-time, email, or messaging actions.
- No file search/open-by-content, no "open the PDF I downloaded".
- No multi-turn task memory ("remind me in 10 minutes to..." works as a timer but
  not as a persisted reminder surviving restart).
- No per-user profiles or voice-based user identification.
- No localization of recognition/responses beyond voice selection.
- No feedback loop ("that was wrong") to correct routing.

### 1.5 Observability gaps
- Metrics are in-process only; lost on exit, not surfaced in the tray.
- No latency breakdown per pipeline stage (STT vs route vs execute vs TTS).
- No crash/exception aggregation beyond logs.

---

## 2. Recommended New Features (prioritized)

### Tier 1 — High value, moderate effort
1. **Conversational context resolution.** Use `turn_history` + `UserMemory` so
   pronouns and follow-ups resolve ("open chrome" → "close it"; "play X" →
   "next one"). This is the single biggest "feels intelligent" win and the
   infrastructure already exists.
2. **Local LLM intent router (optional, offline).** A small local model (e.g.
   via `llama.cpp`/Ollama) that maps free-form speech → a known capability +
   structured slots, with the keyword router as fallback. Keeps everything
   offline and private.
3. **Persistent reminders & scheduled tasks.** Reminders that survive restart
   (JSON-backed), with absolute/relative times and spoken notification.
4. **Low-confidence clarification.** Challenge uncertain transcripts ("did you
   say...?") using STT confidence and fuzzy capability distance.
5. **Dedicated wake-word engine.** Replace always-on full STT with
   openWakeWord/Porcupine to cut CPU and false triggers.

### Tier 2 — High value, higher effort
6. **Extensible skill plugins.** A declared skill interface so capabilities can
   be added as drop-in modules with metadata/verifier, auto-registered.
7. **File & document actions.** "open my latest download", "find the invoice
   PDF", open-by-content via a local index.
8. **Multi-step task execution with state.** Real plans with dependencies,
   partial-failure handling, and resumability (beyond today's linear segments).
9. **Spotify Web API integration** (replace fragile UI automation with the
   official API, OAuth-gated) — removes the biggest reliability liability.

### Tier 3 — Polish / differentiation
10. Tray metrics/diagnostics dashboard (latency, STT hit-rate, success rate).
11. User profiles + optional speaker identification.
12. Encrypted at-rest store for notes/preferences/consent.
13. "Teach me" — user-defined phrase → capability mappings.
14. Multilingual recognition/response.

---

## 3. KIRO Implementation Prompt — Next Development Phase

> Paste the block below into KIRO as the next-phase task.

```
# KIRO TASK: Context-Aware Intent Resolution + Optional Local LLM Router for Baby

## Objective
Make Baby understand follow-up/pronoun commands and free-form phrasing by (a)
consuming the already-captured conversation context and (b) adding an OPTIONAL,
offline local-LLM intent router that maps free speech to a registered capability
+ structured slots, with the existing keyword router (`legacy_process`) as the
guaranteed fallback. Do not regress the 160 passing tests, the governance
pipeline, outcome verification, or safe recovery.

## 1. Inspect First
- Trace: Assistant.run -> CommandRouter.process -> TaskPlanner.plan ->
  _execute_capability. Read ContextManager (turn_history, variables,
  active_window), UserMemory, the registry metadata, and the planner.
- Confirm how `legacy_process` resolves intents and how capabilities declare
  parameters. Do not invent capability names.

## 2. Context Resolution (no new deps)
- Add a resolver that, before planning, rewrites referential commands using
  turn_history and the last-acted entity:
  - pronouns: "it/that/this/them" -> last target (app/site/song/window).
  - ordinals/follow-ups: "the next one", "do that again", "and the second".
- Persist the "last action target" in ContextManager; update it in
  _execute_capability after a successful action (store capability + resolved
  entity). Keep it bounded and thread-safe.
- The resolver must be conservative: if it cannot confidently rewrite, pass the
  original command through unchanged.

## 3. Optional Local LLM Intent Router
- Add an IntentRouter abstraction with two backends:
  - KeywordBackend: wraps the existing legacy_process (always available).
  - LocalLLMBackend: calls a local model (Ollama/llama.cpp) ONLY if configured
    and reachable; times out fast and falls back to KeywordBackend on any error.
- The LLM backend returns {capability, params} constrained to REGISTERED
  capability names (reject/translate anything else to fallback). Never let the
  LLM invent capabilities or free-form shell/system actions.
- Config: new settings LLM_ROUTER_ENABLED (default False), LLM_ENDPOINT,
  LLM_MODEL, LLM_TIMEOUT_MS. Validate like existing _OVERRIDABLE_SETTINGS.
- Preserve ALL governance: the LLM only selects intent; policy, gatekeeper,
  consent, locks, verification, recovery, and audit run unchanged afterward.

## 4. Safety / constraints
- Offline-first: no paid cloud services; LLM backend must be fully local and
  optional. If disabled or unreachable, behavior is identical to today.
- The LLM must never produce executable code or raw commands; it only maps to a
  capability id + validated params schema.
- Keep responsiveness: context resolution and LLM calls must be bounded
  (hard timeout) and must not block the tray.

## 5. Tests (add; do not weaken existing)
- Context: pronoun resolution, ordinal/follow-up, "do that again", no-rewrite
  when ambiguous, thread-safety of last-target.
- IntentRouter: LLM backend disabled => keyword path identical; LLM returns a
  valid capability => routes correctly; LLM returns unknown/invalid =>
  fallback; LLM timeout/exception => fallback; LLM output is schema-validated.
- Regression: full suite + ruff; governance/verification/recovery unaffected.
- Clearly mark any test that needs a real local model as opt-in (env flag),
  mirroring BABY_REALSYSTEM_TESTS.

## 6. Deliverables
- Modified: planner/router integration, ContextManager, settings.
- New: intent router module(s), context resolver, local-LLM backend.
- Report: modified files, design decisions, test evidence (real vs mocked),
  limitations, and remaining risks. Do not claim the LLM path is validated
  unless a real local-model test was executed.
```

---

## 4. Next Architecture

### 4.1 Target shape
```
Speech (wake-word engine) 
  -> Transcribe (STT, confidence)
  -> Context Resolver (turn history + last target + user memory)
  -> Intent Router  [LocalLLM backend | Keyword backend fallback]
       -> { capability, params(slots) }
  -> Governed Execution Pipeline (unchanged)
       policy -> session -> dry-run -> consent -> gatekeeper -> lock
       -> execute -> verify (VERIFIED/FAILED/UNKNOWN/NA) -> recover -> audit/metrics
  -> Response (TTS) + overlay
```

### 4.2 Memory (3 layers)
- **Short-term (session) context** — existing `ContextManager.turn_history` +
  a new `last_action` (capability + resolved entity + timestamp). Drives
  pronoun/follow-up resolution. In-memory, bounded.
- **Long-term preferences** — existing `UserMemory` (JSON). Extend with typed,
  namespaced keys (e.g. `weather.city`, `music.default_service`,
  `apps.aliases`).
- **Episodic log (optional)** — append-only history of (command, intent,
  outcome) for a future "what did I ask earlier" and for offline fine-tuning of
  the intent router. Must respect audit redaction and at-rest encryption.

### 4.3 Local LLM integration (offline, optional)
- **Role**: intent classification + slot filling ONLY — never execution.
- **Backend**: Ollama or llama.cpp server on localhost; a small instruct model.
- **Contract**: prompt includes the registered capability catalog + schemas;
  model must return strict JSON `{capability, params}`; output is validated
  against the registry and rejected to `fallback` if invalid.
- **Fail-safe**: hard timeout, exception → keyword backend; disabled by default.
- **Privacy**: no data leaves the machine.

### 4.4 Multi-step task execution
- Upgrade the planner from linear segments to a small DAG:
  - steps with optional dependencies and a `mandatory` flag,
  - partial-failure policy (stop vs continue),
  - resumability (persist plan + progress so a long task survives a restart),
  - per-step verification already available via the outcome model.
- Keep legacy single-step routing as the default for simple commands.

### 4.5 Extensible skills
- Define a `Skill` interface: `name`, `metadata` (risk tier, scope, params,
  verifier), `match(cmd) -> bool | score`, `handle(speech, **params)`.
- A discovery mechanism auto-registers skills from a `skills/` package into the
  `CapabilityRegistry`, inheriting the full governance pipeline for free.
- Third-party/user skills run under the same policy/consent/verification rules.

---

## 5. Testing Roadmap

### 5.1 End-to-end (production flow)
- Transcript → router → execute → verify, per capability domain, asserting
  spoken output and verification outcome (extend the existing flow tests).
- Compound commands: multi-step plans, stop-on-mandatory-failure, continue
  policies, resumability.
- Context: follow-up/pronoun flows across turns.

### 5.2 Failure & recovery
- Handler exception, handler-success-but-wrong-state (FAILED), UNKNOWN,
  verification timeout bounded, recovery success/failure, and the hard rule
  that high-risk/non-idempotent ops never auto-retry. (Core cases exist; expand
  to new capabilities and multi-step partial failures.)

### 5.3 Security
- Policy block patterns and restricted hours.
- Consent required/denied/expired paths; sensitive-param redaction in audit.
- `type_text`/clipboard guards; LLM router cannot emit non-registered actions or
  raw commands (prompt-injection resistance test).
- At-rest store encryption (once added).

### 5.4 Windows automation (real-system, opt-in)
- Gate behind `BABY_REALSYSTEM_TESTS=1` (pattern already established).
- App launch → process-running verify; volume/mute set→read-back; brightness
  where supported; media session detection.
- Isolate COM-heavy (pycaw + WMI) tests to avoid cross-test native faults.
- A smoke test that launches the tray, sends a typed command through the real
  router, and asserts a verified outcome without the mic.

### 5.5 Non-functional
- Latency budget per stage (STT/route/execute/TTS) with regression thresholds.
- Soak test: long-running passive loop for mic self-healing and memory
  stability (turn_history cap, no leaks).
- Startup: single-instance mutex, elevation path, settings validation.

---

## 6. Production-Readiness Review

### Implemented and verified
- Governed execution pipeline: policy, risk tiers, HITL gatekeeper, consent,
  resource locks, dry-run. (Tested.)
- Outcome verification with explicit VERIFIED/FAILED/UNKNOWN/NOT_APPLICABLE and
  bounded polling. (Tested, incl. opt-in real-system volume/process.)
- Safe, outcome-aware recovery; no auto-retry of high-risk/non-idempotent ops.
  (Tested.)
- Dynamic app discovery (Start Menu + Desktop + UWP) with live re-indexing.
  (Tested + live-verified: 100 shortcuts, 156 UWP apps on the dev machine.)
- Compound-command planner with conservative splitting. (Tested.)
- Audit log with redaction; in-process metrics. (Tested.)
- STT/TTS online+offline fallbacks; mic self-healing; single-instance; tray.
  (Partially tested; speech paths largely mocked.)

### Implemented but needs real-world validation
- Spotify desktop autoplay automation (UI/pixel heuristics) — logic tested with
  mocks; **real Spotify UI behavior is unvalidated and fragile.**
- Brightness/volume real-system round-trips — opt-in; brightness has a known COM
  fault on some machines.
- Media playing/paused and track-change verification — correct by design but
  returns UNKNOWN often due to peak-based detection.
- Long-running passive listening stability and false-trigger rate — not
  measured.

### Not production-ready / missing
- No real NLU or context consumption (follow-ups don't work).
- No at-rest encryption; coarse consent model.
- No end-to-end test from real microphone input.
- No crash/latency telemetry surfaced; metrics are ephemeral.
- Python 3.13 incompatibility (pinned to 3.10–3.12).

### Verdict
- **Suitable now** for personal/daily single-user Windows use by a technical
  user. Strong, unusually mature safety/verification core.
- **Not yet** a shippable multi-user product. The gating items for "product"
  are: replace Spotify UI automation with the Web API, add context/NLU, add a
  real end-to-end test harness, encrypt the at-rest store, and surface
  telemetry. The next-phase KIRO prompt (Section 3) targets the highest-leverage
  of these (context + intent) first.

---

## Appendix — Priority Sequencing

1. Context resolution + low-confidence clarification (Tier 1, infra exists).
2. Optional local-LLM intent router (Tier 1, offline/private).
3. Spotify Web API to retire UI automation (Tier 2, biggest reliability win).
4. Persistent reminders + extensible skills (Tier 1/2).
5. End-to-end + real-system test harness and tray telemetry (readiness).
6. At-rest encryption + consent lifecycle (security).
