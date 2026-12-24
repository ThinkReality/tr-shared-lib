# Changelog

All notable changes to tr-shared-lib will be documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.116.0] - 2026-12-25

Celery results are off by default (plan `2026-12-25-celery-results-off-by-default.md`). A Redis result backend
subscribes to the result channel of every task it sends and never reads the replies; on 2026-12-22 the resulting
reconnect loop used up the Railway limit. Relocking stops this for every task sent through an app built with
`create_celery_app`. It does not cover a `@shared_task` sent from a process that never imports that app: Celery then uses
its own default app and stock Redis backend.

### Changed
- **Breaking:** `create_celery_app(result_backend=...)` is keyword-only and optional. Omitted, results are off, even when
  `CELERY_RESULT_BACKEND` is set, and `result_expires` is `None`.
- **Breaking:** with a `redis://` or `rediss://` `result_backend`, results are stored and read by id
  (`AsyncResult(id).state` / `.result`). `.get()`, `.then()` and `group()` raise `NotImplementedError`.

### Added
- `tr_shared.celery.result_backend.ReadByIdRedisBackend`, the backend behind that behaviour.
- `assert_sends_open_no_result_subscription(app)` in `tr_shared.testing`: fails when a beat entry or `send_task` opens a
  result subscription.

## [0.115.0] - 2026-11-04

Env-only config and hermetic tests (plan `2026-10-29-env-only-config-hermetic-tests.md`, tasks L1-L6). Breaking:
services adopt it in their own relock PR.

### Added
- `tr_shared.testing.config`: `ENV_PASSTHROUGH` (entry -> reason), `INFRA_ENV`, `POLICY_ENV`, `CONTROL_ENV`,
  `PLUGIN_OWNED_ENV` and `passes_scrub()`. `TestingConfig.env` holds `[tool.tr_testing.env]`.
- The pytest plugin, once a service opts in, scrubs the environment to `ENV_PASSTHROUGH`, exports the service's
  `[tool.tr_testing.env]` table and assigns `POLICY_ENV` (`ENVIRONMENT=test` and fake auth values) before the
  unit-lane return, the `TEST_DATABASE_URL` branch and provisioning.
- `LOOPBACK_HOSTS` in `tr_shared.db.utils`; `LOCAL_DB_HOSTS` is derived from it.
- G18 `assert_no_dotenv_loading(repo_root, *, allowlist=None)`.
- G19 `assert_env_example_is_portable(repo_root)` and G21 `assert_settings_are_env_safe(repo_root, *, package="app")` in
  `tr_shared.testing.env_contract`, with `settings_classes(root)` and `unclaimed_env_keys(path, classes)`. G19 reads
  `# ` after a space as an inline comment, as uv, compose and python-dotenv all do; a `#` after anything else,
  a tab included, is part of the value; a tab before `#` fails with "use a space before #".
- `declared_env_keys_by_sensitivity` in `tr_shared.config.env_audit` (was private).
- `entry_modules(*scripts)` in `tr_shared.testing.role_dispatch`, and `assert_entry_points_require_database_url(repo_root)`:
  every module `deploy.sh` or `docker-entrypoint.sh` launches, and alembic per tracked `alembic.ini`, run with
  `DATABASE_URL=""` and must exit non-zero with a validation error for a settings class under `app/` naming
  `DATABASE_URL` (10 s per case). `settings_class_names(root)` in `env_contract` finds those names by AST.
- `CsvList` in `tr_shared.config`: a comma-separated list setting; a value starting with `[` or `{` fails.
- Extra `uvicorn = ["uvicorn[standard]==0.54.0"]`.

### Changed
- `[tool.tr_testing]` is parsed strictly: an unknown key, a wrong-typed or empty known key, a table without
  `service`, a non-table `env`, a non-string table value or a plugin-owned table key is a `pytest.UsageError`.
- G1: `TEST_DATABASE_URL` and `TEST_REDIS_URL` must name `localhost`, `127.0.0.1` or `::1`, else
  `pytest.UsageError` (was `SystemExit`, database URL only, compose hosts accepted).
- The controller mints a fresh `TR_TESTING_RUN_ID`; only xdist workers reuse one.
- G9 is `assert_no_env_mutation_in_tests(repo_root, *, allowlist=None)` (no alias): every file under
  `repo_root/tests`, any key, every direct write form. G9, G15, G18, G19 and G21 take `repo_root` first and
  everything else keyword-only; each finds its own `tests/`, `app/` or `.env.example`.
- G15 takes its owners from `settings_classes(repo_root / "app")` plus `extra_classes` and checks
  `[tool.tr_testing.env]` keys.
- File walks, the consumer scan and the plugin's lane marker match paths relative to their root
  (`IGNORED_DIRS`), so a repo under `.worktrees/` or a directory named `api` is handled.
- `BaseServiceSettings` reads no `.env` file. `DATABASE_URL` is required and non-blank in every environment.
- `parse_env_keys` raises on a missing, unreadable or non-UTF-8 file.

### Removed
- `log_unclaimed_env_keys`, `config_owner_classes` and the `tr_shared.config` exports of the env audit.
- `BaseServiceSettings.AUTH_LIB_GATEWAY_SIGNING_SECRET`, `AUTH_LIB_CRM_CORE_URL`, `AUTH_LIB_SERVICE_TOKEN`, their
  `*_VAULT_UUID` fields and production checks: shared-auth-lib's settings own them.
- `tr_shared.vault.resolve_vault_secrets`. `VaultService` stays for per-tenant secrets.

### Fixed
- Webhook rate limiting now applies. `create_webhook_router` read `allowed`, `limit`, `remaining` and `reset_at` from
  the `RateLimitInfo` that `RateLimiter.check` returns, which has none of them; the `AttributeError` was swallowed and
  every webhook was allowed. A blocked check answers 429 `WEBHOOK_RATE_LIMIT_001` with the blocked window's headers.
  Only a Redis or connection error (`RedisError`, `OSError`) still allows the request, logged; any other error raises.
- `run_needs_infrastructure` classifies each path relative to the pytest rootdir (`root=`), resolving it from the
  invocation directory (`invocation_dir=`), so an absolute path to a unit dir in a checkout under `api/` no longer
  provisions a container. A path outside the root provisions.

## [0.114.0] - 2026-10-29

### Added
- `ErrorCategory` in `tr_shared.contracts`: the CATEGORY segment of an error code. Each value is the `category` of
  exactly one shared exception, and the exception classes reference it, so the list is defined once.
- `BadGatewayError` (502, category `BAD_GATEWAY`). No category covered 502, so the gateway's own 502s could not be
  standard. `PortalError` is now a `BadGatewayError`: a code-less portal error renders `{P}_BAD_GATEWAY_000`, and
  the guard holds portal codes to `BAD_GATEWAY`.
- `ServiceCache(redis_url, key_prefix, *, max_connections, socket_timeout=5, socket_connect_timeout=5)` in
  `tr_shared.cache`: a service's one `CacheService` and the pooled client behind it. `max_connections` has no
  default, so adopting it cannot resize a pool; `key_prefix` is public for code that builds raw keys. `service()` answers `None`
  while Redis is unreachable and tries again on the next call; `client()` returns the raw client behind it, for
  Lua, pipelines and readiness; `close()` releases the pool. Concurrent first callers share one cache: a
  late builder closes its own pool instead of leaking it. Six services each wrote this singleton by hand.

### Fixed
- `CacheProviderFactory.create_and_initialize` closes the adapter it built when `initialize()` fails. It
  raised and left the pool behind, so every call during a Redis outage leaked one.

### Changed
- **Breaking:** `assert_error_codes_carry_prefix` checks the whole code, not only its prefix. 243 literals in seven
  services passed the old prefix-only check.
  - CATEGORY must be an `ErrorCategory` (`AUTHZ`, `DB`, `SERVICE_UNAVAILABLE`, `BUSINESS` and entity names such as
    `TEAM_NOT_FOUND` were in use).
  - CATEGORY must be the raising class's category. Classes are followed through subclasses in the service and in
    this library, and codes held in `Codes.NAME`, `Enum.NAME.value` or a module constant are followed to their
    literal. A class name defined twice with different categories is skipped.
  - NNN is `001` or higher: `000` and `HTTP_<status>` belong to the handler.
  - `code=` may not be built at runtime (f-string, `+`, `%`, `.format()`): the guard cannot read it.
  - `detect_unprefixed_error_code` is renamed `detect_nonstandard_error_code`.
  - Still checked against the category list only: classes built directly on `BaseAPIException(status_code=...)`,
    codes passed through a helper's own parameter, and a class name the service defines twice with different
    categories (tr-content-platform's cms and listing modules both define `ValidationError`).
- **Breaking:** the library's own codes follow the same rule, checked by a self-test:
  - `PORTAL_ERROR_001` → `PORTAL_BAD_GATEWAY_001`, `PORTAL_DUPLICATE_001` → `PORTAL_CONFLICT_001`,
    `PORTAL_SERVER_001` → `PORTAL_INTERNAL_001`
  - `HIKCENTRAL_UNSAFE_URL_001`/`_002`/`_003`, `HIKCENTRAL_UPSTREAM_001`, `HIKCENTRAL_RESPONSE_001`,
    `HIKCENTRAL_LICENSE_001` → `HIKCENTRAL_UNAVAILABLE_002` .. `_007`
  - `INTERNAL_CLIENT_ENVELOPE_001`/`_002`, `INTERNAL_CLIENT_HTTP_001` → `INTERNAL_CLIENT_UNAVAILABLE_002` .. `_004`
- `InternalServiceClient` reads the downstream error from the canonical envelope (`{"error": {"message", "code",
  "detail"}}`). It read `code`, `detail` and `error` from the top level, which no service sends since the envelope
  was standardised: the downstream code was always lost, `detail` held the whole error object, and a 404 became
  `NotFoundError(resource=<dict>)`, a dict repr in the client-facing message. An error that carries no code is
  re-raised without one, so the caller's handler renders `{P}_{CATEGORY}_000`; it answered `INTERNAL_CLIENT_001` for
  seven different statuses.

**Consumer action** (the relock and the renames land together, or the guard fails the relock):
- Rename every code the guard reports.
- Replace the cache singleton in `app/core/redis.py` with one `ServiceCache(...)`.

## [0.113.0] - 2026-10-28

### Changed
- **Breaking:** `create_health_router(service_name, version, *, engine, redis)` runs the readiness probes itself.
  `engine` returns the service's `AsyncEngine`; `redis` is its zero-arg async Redis getter, and `None` reads as not
  ready. `db_check`/`redis_check` are gone: seven services each wrote their own SELECT 1 and PING, with three
  different timeouts, and two logged nothing. Both checks run concurrently, each bounded by `PROBE_TIMEOUT_SECONDS`
  (`DB_CONNECT_TIMEOUT_SECONDS + 1`, 4 s: above a new connection's own budget, under the 5 s `scripts/dev.sh` waits).
  A failure logs `health_check_failed` with `check`, `error_type` and `error`.
- **Breaking:** `ComponentCheck.error` is removed. Readiness answered `str(exc)` to anyone, and tr-lead-management's
  raising probe put the connection error in it.
- **Breaking:** the shared exception classes default to no code. Each declares a `category`, and
  `base_api_exception_handler` renders a code-less one as `{P}_{category}_000`: `VALIDATION`, `AUTH`, `FORBIDDEN`,
  `NOT_FOUND`, `CONFLICT`, `CONTENT_TOO_LARGE`, `RATE_LIMIT`, `DATABASE`, `INTERNAL`, `UNAVAILABLE`, `TIMEOUT`. A
  `BaseAPIException` subclass without a category renders `{P}_HTTP_<status>`. The old defaults (`NOT_FOUND_001`, ...)
  carried no service prefix, and 265 raise sites in five services relied on them. A code-less `ValidationError`,
  `ConflictError` or `InternalServerError` shares its code with the framework's 422, idempotency 409 and unhandled
  500.
- **Breaking:** `BaseAPIException.to_dict()` is removed. It has no app, so it cannot render a default code; the
  registered handler is the one renderer.
- The validation handler answers with `HTTP_422_UNPROCESSABLE_CONTENT`; Starlette 1.0 deprecates
  `HTTP_422_UNPROCESSABLE_ENTITY`. The `middleware` extra requires `starlette>=0.48.0`, the release that added it.

### Added
- `assert_error_codes_carry_prefix(app_root, prefix, module_prefixes=None)` and `detect_unprefixed_error_code` in
  `tr_shared.testing.guards`: fail on a code-shaped string literal (`..._NNN`), or a `code=` literal passed to an
  `*Error`/`*Exception` constructor or `super().__init__`, that does not read `{PREFIX}_..._NNN` for its module.
  Replaces the copies in tr-media-service and tr-realty-data-hub.

**Consumer action** (the relock and the edits land together: the old `db_check=`/`redis_check=` call fails at
import):
- `create_health_router(..., engine=lambda: engine, redis=get_redis_client)`; tr-whatsApp-marketing-agent passes
  `engine=get_engine`. Delete the service's own probes.
- Call `assert_error_codes_carry_prefix` from `tests/architecture/` and rename the codes it reports.
- Update assertions on the old bare default codes.

## [0.112.0] - 2026-10-28

### Changed
- **Breaking:** `register_exception_handlers(app, *, code_prefix)` requires the service's error-code prefix
  (upper-case letters only) and stores it on `app.state`. Every code the library mints for itself now carries it,
  with the reserved number `000` so it never collides with a service's own `001`+:
  - request validation 422 and `UnstorableTextMiddleware` 422: `VALIDATION_ERROR` → `{P}_VALIDATION_000`
  - `GlobalErrorHandlerMiddleware` unhandled 500: `INTERNAL_ERROR` → `{P}_INTERNAL_000`
  - `APIIdempotencyMiddleware` 409: `IDEMPOTENCY_CONFLICT` → `{P}_CONFLICT_000`, now built with
    `build_error_envelope`
  - framework HTTP errors: `HTTP_<status>` → `{P}_HTTP_<status>`
- `http_exception_handler` is registered for Starlette's `HTTPException`, the base FastAPI's subclasses. Starlette's
  router raises its own for unknown routes and wrong methods, so those answered FastAPI's `{"detail": ...}` instead of
  the canonical envelope. Statuses that allow no body (204, 304, 1xx) answer without one, as FastAPI's default did;
  headers such as a 405's `Allow` pass through.

### Added
- `framework_error_code(app, suffix)` and `set_error_code_prefix(app, code_prefix)` in
  `tr_shared.schemas.error_envelope`, plus the `VALIDATION_CODE`, `INTERNAL_CODE` and `CONFLICT_CODE` suffixes.
  `framework_error_code` raises `RuntimeError` when the app never registered a prefix.

**Consumer action:** pass `code_prefix=` to the one `register_exception_handlers` call in `main.py` (GATEWAY, CRM,
CONTENT, LEAD, MEDIA, PEOPLE, REALTY, WAM), and to test apps that build the stack themselves. Update assertions on
the old codes.

## [0.111.0] - 2026-10-27

### Added
- `assert_no_raw_http_exceptions` and `detect_raw_http_exception` in `tr_shared.testing.guards`: fail when app code
  constructs a raw `HTTPException`, under any import alias or through a subclass defined anywhere in the scanned
  tree. `BaseAPIException` and its subclasses are the sanctioned form. The shared handler renders a raw one's
  `detail` with `str()`, so tr-api-gateway's readiness 503 sent a Python dict repr under code `HTTP_503`. Catching one
  (`except HTTPException`) stays allowed. Replaces the per-service copies in tr-media-service and tr-content-platform,
  the latter of which checked 7 hard-coded files.

### Changed
- **Breaking:** `create_rate_limit_dependency` requires `code=`, the caller's prefixed error code, and refuses with a
  `RateLimitError` under it. It raised a raw `HTTPException`, so every refusal reached the client as `HTTP_429`.
  `RateLimitError` takes optional `headers`, merged with `Retry-After`, so the `X-RateLimit-*` headers survive.
  **Consumer action:** pass `code=` at every call site (tr-crm-core 9, tr-people-finance 2,
  tr-whatsApp-marketing-agent 1).
- The library runs `assert_no_raw_http_exceptions` on its own source.

## [0.110.0] - 2026-10-27

### Added
- `assert_not_found_names_a_resource` and `detect_not_found_sentence` in `tr_shared.testing.guards`: fail when a
  `NotFoundError` (or a subclass, including `PortalNotFoundError` and service subclasses defined anywhere in the
  scanned tree) gets a sentence containing "not found" as its `resource`. `NotFoundError` appends " not found"
  itself, so callers that passed a sentence sent "Job posting with slug 'x' not found not found" to clients.
  tr-people-finance, tr-crm-core and tr-content-platform shipped 29 such sites.

## [0.109.0] - 2026-10-26

### Added
- `ContentTooLargeError` (413, `CONTENT_TOO_LARGE_001`) in `tr_shared.exceptions`: request content over a size limit
  or over the remaining storage quota. Before, there was no shared 413 class, so tr-media-service raised a private
  error and copied its operator-facing text into `HTTPException(detail=...)`; on quota exceeded that text carried
  the tenant ID to anonymous career uploads. tr-realty-data-hub hand-builds its own 413 as well.

## [0.108.0] - 2026-10-25

### Changed
- The idle-connection check (a pooled connection unused for `DB_IDLE_PING_AFTER_SECONDS`) now validates with one
  simple-protocol statement, `IDLE_PING_SQL` (`tr_shared.db.session`), sent through SQLAlchemy's public
  `AdaptedConnection.run_async`. SQLAlchemy's asyncpg `do_ping` wraps its ping in BEGIN/ROLLBACK for pgbouncer
  transaction mode, which cost four round trips: measured on staging (Singapore compute, Mumbai pooler) 251 ms
  against 63 ms. At low traffic almost every request found its connection idle, so content's public listing detail
  took ~0.9 s instead of ~0.65 s. A simple-protocol statement carries no prepared statement, so the pgbouncer issue
  the transaction guards against (SQLAlchemy #10226) does not apply. A dead connection is still replaced.

### Fixed
- The idle-connection ping is bounded by `DB_IDLE_PING_TIMEOUT_SECONDS` (0.5 s), and a failed ping terminates its
  connection instead of closing it gracefully. Before, the ping inherited the statement cap (20 s request, 60 s
  background), and on a stalled network (a dropped NAT entry, a hung pooler) the checkout then never returned
  (asyncpg 0.31's unbounded `close()`, next entry). Terminating skips SQLAlchemy's graceful close, which can take its
  full 2 s even on asyncpg 0.32; a `SELECT 1` leaves nothing on the server to cancel. A checkout's worst case is now
  `DEFAULT_POOL_TIMEOUT_SECONDS + DB_IDLE_PING_TIMEOUT_SECONDS + DB_CONNECT_TIMEOUT_SECONDS` (5.5 s), inside
  shared-auth-lib's 6 s auth budget.
- `asyncpg>=0.32.0` (was `>=0.29.0`). A statement that times out on a stalled connection no longer holds its
  checkout forever: asyncpg 0.31's `close()` waited without a bound for the server to answer the cancel, so
  SQLAlchemy's invalidation never returned and every stall leaked a pool slot until `POOL_EXHAUSTED`. 0.32.0 honors
  `close(timeout=...)` while a cancellation is pending (asyncpg #1361), which bounds SQLAlchemy's graceful close at
  2 s and still lets the server cancel the statement (SQLAlchemy #10717). Services move on their next relock.

## [0.107.0] - 2026-10-25

### Added
- `AUTHENTICATED_USER_ID` (`tr_shared.middleware`): a request-state key `LoggingMiddleware` reads after the inner
  app has run. When it holds a non-empty `str`, `request_completed` and `request_failed` carry it as `user_id`;
  otherwise the field is absent. `request_started` is unchanged, since authentication has not run yet. This lets the
  gateway put `LoggingMiddleware` outside its JWT middleware, so 401s reach the request log, and still log the user.

### Removed (breaking)
- `DurableEventPublisher` no longer accepts `source_service`; remove the argument (the event source is the
  drainer's `EventProducer` Feature). It was copied into the outbox row's `metadata` JSON, a second, unvalidated
  declaration of the source that nothing read. The row's `metadata` is now exactly the caller's `metadata` (or `{}`).
  Passing `source_service=` raises `TypeError` at construction.

### Changed
- `DurableEventPublisher` tests run against real Postgres (`tests/integration/test_durable_publisher.py`) and read the
  stored row back; the mocked-session unit tests are gone.

## [0.106.0] - 2026-10-24

### Added
- `RESOLVED_CLIENT_IP`: a request-state key `client_ip` returns before reading any header. The gateway is the one
  process that resolves the browser IP itself (from the BFF-vouched `X-Original-IP`); setting this key lets the
  shared `LoggingMiddleware` and webhook router log that IP instead of the edge-set `X-Real-IP`, which for frontend
  traffic is the BFF server.
- `tr_shared.testing.assert_no_local_client_ip_derivation`: fails when code outside an allowlist reads
  `X-Forwarded-For`, `X-Real-IP` or `X-Original-IP`, or the socket peer. A third client-IP rule survived in
  shared-auth-lib's `require_auth` because every existing guard scanned one repository; this one runs in each.

## [0.105.0] - 2026-10-21

### Added
- `tr_shared.client_ip`: `client_ip(connection)` and `GATEWAY_VERIFIED`, moved here from shared-auth-lib so the
  rule has one home both libraries can import. It returns `X-Original-IP` only once the gateway signature has been
  verified, otherwise the edge-set `X-Real-IP`, otherwise the socket peer. `X-Forwarded-For` is never read.

### Fixed
- `LoggingMiddleware` logged `client_ip` from `X-Forwarded-For`, which the Railway edge overwrites with the gateway's
  egress address, so every downstream request log showed the gateway instead of the caller. It now uses
  `client_ip` on `request_completed` and `request_failed`, resolved after the inner app has run so the gateway's
  verification is known. `request_started` no longer carries `client_ip`: at that point nothing is verified yet.
- The webhook router keyed its rate limit and stamped `WebhookEvent.ip_address` from `X-Forwarded-For` too; both
  use `client_ip` now.

## [0.104.0] - 2026-10-20

### Added
- `HttpHeader.BFF_TOKEN` (`X-BFF-Token`). The frontend BFF sends it with the browser's IP in `X-Original-IP`; the
  gateway honours that IP only when the token matches, so the real client IP reaches downstream services and
  Supabase Auth instead of the BFF's egress address.

### Removed (breaking)
- `RateLimitMiddleware` and `default_identifier_extractor`. They ran before authentication and keyed on the socket or
  forwarded IP, which behind the gateway is one edge address for every caller, so the limit was one shared bucket.
  No service installs them since the 2026-10-20 media and WAM changes. Use `create_rate_limit_dependency` with a
  per-user, per-site or per-body identifier.

## [0.103.0] - 2026-10-19

### Changed (breaking)
- `create_rate_limit_dependency(limiter, *, identifier=...)`: `identifier` is a required FastAPI dependency that
  returns the bucket key. The key used to come from `request.state.auth_context`, which is set only once
  `require_auth` has run, so the same call keyed per user or per IP depending on dependency order: router-level auth
  gave per-user buckets, route-level auth gave one IP bucket shared by every caller behind the gateway. Declaring the
  identifier as a dependency makes FastAPI resolve it (and anything it depends on) first. A call without
  `identifier=` raises `TypeError` where the dependency is built: at import for module-level builds, on the first
  request for builds inside a request handler. A direct `await dep(request)` call no longer works; mount the
  dependency with `Depends`. Relock verification must hit the rate-limited routes, not just boot the service.
- `default_identifier_extractor` no longer reads `request.state.auth_context`. It is the pre-authentication
  `RateLimitMiddleware` key, where that state is never set.

### Removed
- The `rate_limit` decorator. It had no callers and cannot resolve a dependency-based identifier.

## [0.102.0] - 2026-10-19

### Added
- `ServiceHTTPClient(transport=...)`. The client built its `httpx.AsyncClient` internally, so a test could not reach
  the third-party boundary without patching the client or faking `HTTPStatusError`, which skipped the retry and
  circuit-breaker path. Pass an `httpx.MockTransport` (e.g. `MockTransportBuilder().build()`) and the real request,
  retry and breaker code runs.

## [0.101.0] - 2026-10-18

### Fixed
- `BaseRepository.soft_delete` marked only the soft-delete columns a model happened to have, then returned `True`.
  On a model with no `deleted_at` it changed nothing but `updated_at` (and `is_active`, if present) and still reported
  the row as deleted. It now raises `TypeError` for such a model, before any query runs.

### Fixed
- G5 matched an auth middleware name anywhere inside any call, so the guard's own call site
  (`auth_middleware={"JWTMiddleware"}`), a log line or an `Exemption(reason=...)` naming the middleware failed the build.
  It now reads only the string target of `patch(...)` / `patch.multiple(...)` / `setattr(...)` (f-strings and `target=`
  included) and matches whole dotted segments. Object targets and the `DEV_MODE_BYPASS` flag are caught as before.

## [0.100.0] - 2026-10-17

### Added
- `assert_no_auth_chain_bypass(..., auth_dependencies=..., auth_middleware=...)`. G5 knew only the shared-auth-lib chain
  (`require_auth`, `GatewayHMACMiddleware`, ...), so a service that authenticates with its own middleware and
  dependencies ran it green while its tests patched that chain to pass-through. The names a service passes extend the
  defaults.

### Fixed
- `resolve_vault_secrets` ran its own copy of the Vault read query with no timeout, so a blocked `vault.secrets`
  table hung service startup indefinitely. It now reads through `VaultService.read_secret`, the one Vault read path,
  and inherits its timeout; a timed-out field keeps its plain env var value like any other failure. The connection is
  opened before the timed read, so a slow cold connect still waits rather than falling back, and a failed field rolls
  the session back, so the fields after it still resolve.

## [0.99.0] - 2026-10-17

### Fixed
- `APIIdempotencyMiddleware` and `WebhookIdempotencyGuard` stored the first `get_redis_client()` result on the instance,
  so the per-loop rebuild from 0.98.0 never reached them. On a later event loop the `SET NX` reached Redis but its reply
  was read on a closed loop: the middleware failed open and left the key's `processing` lock behind, so a retry of that
  key got 409 for five minutes, and the guard reported a duplicate webhook as new. Both now ask `get_redis_client()` on
  every use.
- `EventProducer` built a raw `redis.from_url` client: bound to the first event loop, and with no socket timeout,
  keepalive or dead-socket guard. It now holds a `LoopBoundRedis` (50 connections, 5 s timeouts).
- `EventConsumer` built raw `redis.from_url` clients for its reads and for shutdown deregistration. Both are now built
  by `build_connection_pool`, with a socket timeout of `block_ms` plus 5 s so a blocking read is never cut short.
  `disconnect()` closes the pool it owns.

### Changed
- `InMemoryIdempotencyChecker(redis_url=..., group_name=..., ttl_days=...)` replaces `redis_client=`. Every caller
  built that client with a raw `redis.from_url`; the checker now owns a `LoopBoundRedis` and closes it in `aclose()`.

### Removed
- `EventProducer.set_redis()`. Its callers handed it a loop-bound client from another pool, which is the bug above.
  Construct the producer with `redis_url` instead.

### Added
- `tr_shared.testing.assert_no_unpooled_redis_clients(app_root)`: fails on a `from_url` client that is not the
  context expression of a `with`/`async with` block. The lib runs the same detector over `src/tr_shared`.

**Consumer action:**
- Replace `producer.set_redis(client)` with `EventProducer(redis_url=..., ...)` (people-finance `app/main.py`,
  crm-core `notification/utils/event_producer.py`). Code that read `producer._redis` as a redis client must call
  `producer._redis.client()`.
- Replace `InMemoryIdempotencyChecker(redis_client=aioredis.from_url(url), ...)` with
  `InMemoryIdempotencyChecker(redis_url=url, ...)` (crm-core activity consumer and notification worker,
  lead-management consumer).
- Add `assert_no_unpooled_redis_clients(APP)` under `tests/architecture/`.

## [0.98.0] - 2026-10-17

### Fixed
- `StandardRedisAdapter` and `get_redis_client()` kept the client they built on first use for the life of the process.
  A redis-py asyncio connection works only on the loop that opened it, so the first call on any later event loop failed
  with `Event loop is closed`. The `CacheService` of crm-core, media, people-finance and lead-management sits on this
  adapter, which is why crm-core's calendar tests rebuilt the cache singleton before each test. Both now hold a `LoopBoundRedis`, so each event loop gets its own
  client and the same object serves every loop.

### Changed
- `StandardRedisAdapter.client` is the current loop's client. The adapter no longer has `_client` or `_pool`; the
  shared methods in `BaseRedisAdapter` read `self.client`.

### Added
- `LoopBoundRedis.aclose()` closes the client bound to the running loop and forgets it. A client bound to another loop
  is dropped, not closed, since its loop can no longer run the close.

**Consumer action:** read the adapter's client through `.client`, never `._client`. people-finance's
`_extract_redis_client` uses `getattr(provider, "_client", None)` and would silently return `None` on this version.
Reset the shared client with `close_redis_client()`, not by writing `tr_shared.redis.client._client`. Test fixtures that
rebuild a `CacheService` because of a closed event loop, such as crm-core's `_fresh_cache_singleton`, can be deleted.

### Removed
- `VaultService.create_secret` no longer raises `DatabaseError` when Vault returns no id. `vault.create_secret`
  always returns one, so the branch could not run. Its tests now run against real Vault in
  `tests/integration/test_vault.py` instead of a fake session that only checked the SQL text.

## [0.97.0] - 2026-10-16

### Added
- `tr_shared.redis.LoopBoundRedis(url, *, max_connections, socket_timeout, socket_connect_timeout, decode_responses)`.
  `.client()` returns a Redis client whose pool belongs to the running event loop, and builds a new one when the loop
  changes. A redis-py asyncio connection works only on the loop that opened it. The URL is checked at construction.

### Fixed
- `RateLimiter(redis_url=...)` kept the client it built on first use for its whole life. A limiter that outlived its
  event loop got `Event loop is closed` on the next loop's first call and quietly fell back to the memory counter. When
  the pool's 10 s health check ran first, the request never reached Redis, so the Redis and memory counters each saw
  part of the traffic and the limit was not enforced. In WAM, `test_rate_limit_tenant_isolation` failed with
  `assert 200 == 429` whenever an earlier test on the same xdist worker had used the limiter more than 10 s before.
  crm-core calendar hid the same bug with a test fixture that reset the limiter's private client. The `redis_url`
  limiter now uses `LoopBoundRedis`. A `redis_client` or `redis_provider` stays the caller's to manage.

**Consumer action:** none for `RateLimiter`. Delete any test fixture that resets a limiter's `_redis_client`.

## [0.96.0] - 2026-10-15

### Added
- `tr_shared.testing.roundtrip_database(database_url, suffix="roundtrip")`. A context manager that creates an empty
  `<db>_<suffix>` next to the test database, owned by `APP_ROLE` and laid out with `DATABASE_LAYOUT`. It yields that
  database's URL and drops it on exit, even if the body raises. Seven services each had their own copy of this fixture,
  and the copies disagreed:
  - No copy laid the database out like staging. Gateway, crm-core and people-finance created `pgcrypto` in `public`,
    but staging keeps it in `extensions`. content-platform seeded its own list of three extensions, including
    `btree_gin`, which staging does not have. The others created a bare database.
  - Four copies called `pytest.skip` when Postgres was unreachable.
  - Every copy pointed the service at the new database by writing `DATABASE_URL` and calling
    `get_settings.cache_clear()`. That leaves the process with two settings objects: code that read settings at import
    keeps the old one, and later `monkeypatch.setattr(get_settings(), ...)` calls miss it. In lead-management, the Slack
    alert test failed whenever it ran after the round-trip test.

**Consumer action:** replace the local round-trip fixture with `roundtrip_database(...)`. Point the live settings object
at the yielded URL with `monkeypatch.setattr`. Do not write `os.environ` and do not call `cache_clear`.

## [0.95.0] - 2026-10-15

### Added
- `tr_shared.testing.guards.assert_every_test_file_has_a_lane(tests_root)` (G16). It fails when a `test_*.py` sits in a
  folder `lane_for_path` cannot place in the unit or integration lane. Such a file gets Postgres and Redis provisioned
  for any run that names it, and it is left out of `make test` unless it also happens to be under `UNIT_PATHS`. On
  2026-10-15, 26 files across 6 services were laneless. tr-realty-data-hub had a local copy of this rule; this is the
  single definition.

**Consumer action:** add `tests/architecture/test_every_test_file_has_a_lane.py` calling it with `TESTS_ROOT`. Realty
replaces its local copy.

## [0.94.2] - 2026-10-15

### Fixed
- A fresh Postgres container could be declared ready while the image's temporary init server was still up; the
  plugin's next statement then died with `FATAL: terminating connection due to administrator command`
  (tr-crm-core, first run on 0.94.1). The Supabase image runs its init scripts on a socket-only server for about
  1.3 s, longer than the 3-probe streak. The ready probe now connects over TCP to 127.0.0.1, which only the final
  server listens on (`trust` inside the container, so no password).

**Consumer action:** skip 0.94.0 and 0.94.1; relock to this release.

## [0.94.1] - 2026-10-15

### Fixed
- 0.94.0 broke every consumer without the `[db]` extra at pytest start (shared-auth-lib:
  `ModuleNotFoundError: No module named 'sqlalchemy'`). `testing/config.py` is loaded by the `pytest11` plugin in
  every venv, and `admin_database_url` imported SQLAlchemy at module level; it now uses `urllib.parse`.
- `tests/config` was not in CI's hand-picked pytest scope, so `test_import_surface.py`, the guard written after the
  same failure in 0.78.0, never ran in CI. It does now.

**Consumer action:** skip 0.94.0; relock straight to this release.

## [0.94.0] - 2026-10-15

### Changed
- The test plugin's Postgres is now `supabase/postgres:17.6.1.178`, the same image family, major and minor as hosted
  Supabase (staging: PostgreSQL 17.6, `supabase_vault` 0.3.1). It was `postgres:16-alpine`: one major behind, no
  Vault, no Supabase roles.
- Tests and migrations connect as `postgres`, a non-superuser, the role staging apps use; container admin DDL runs as
  `supabase_admin`. Every test database is created `OWNER postgres`. A migration that only works as a superuser now
  fails in the integration lane instead of on deploy.
- Test databases get staging's extension layout (`testing.config.DATABASE_LAYOUT`, part of the reuse key):
  `pgcrypto` and `uuid-ossp` in `extensions`, `pg_trgm` in `public`, `supabase_vault` in `vault`.

### Removed
- `[tool.tr_testing] extensions` and the `btree_gin` default. No service set the key, no migration uses `btree_gin`,
  and staging does not have it.

### Added
- `tr_shared.testing.admin_database_url(database_url)`: the same database as `supabase_admin`, for fault injection on
  objects the app role cannot alter (rename `vault.create_secret` away and back).

**Consumer action:** relock, then run the integration lane once; every reuse key changes, so the first run builds a
new container per service. tr-crm-core must delete `tests/_vault_stub.py` in its relock PR: real Vault's functions
belong to `supabase_admin`, so the stub's DDL fails with `permission denied for schema vault`. Its fault-injection
fixtures move to `admin_database_url` (offline, slow read) or a held `LOCK TABLE vault.secrets` (slow write).

## [0.93.0] - 2026-10-14

### Fixed
- The testing plugin no longer clones a database for the pytest-xdist controller. The controller runs no
  tests, but `provision()` cloned `<svc>_<key>_<run>_main` for it and dropped it at teardown on every
  `-n` run. The clone now happens at `pytest_sessionstart`, once xdist has decided whether this process
  distributes (it registers `dsession` only then), so `-n 0`, `-n auto` resolving to 0 and runs without
  xdist still get their database. New `stack.create_run_database()`; `provision()` builds containers
  and the template only.

**Consumer action:** relock only. New constraint: nothing may connect to `DATABASE_URL` before
`pytest_sessionstart`, because the run database does not exist until then. A fleet scan on 2026-10-14
found no conftest or test helper that does.

## [0.92.0] - 2026-10-13

### Added
- `listing_internal.listing_owners_batch()` (`POST /api/v1/listing/internal/listings/owners:batch`) with
  `ListingOwnersRequest` (`tenant_id`, 1–500 `listing_ids`, unknown keys rejected), `ListingOwnerRow`
  (`listing_id`, `owner_id`, `owner_name`; both owner fields required, nullable) and `ListingOwnersResponse`.
  One row per requested listing the tenant has, soft-deleted included; an unknown id has no row. `owner_id`
  is `str` because the provider stores the owner as untyped JSONB, so callers keep validating it.
  Lead's pooled-portal sweep re-fetched 267 full listings by reference every 5 minutes to read their owner;
  this lets it ask once (Phase R5, `plans/2026-10-12-ci-cost-and-speed.md`).

**Consumer action:** none. tr-content-platform serves it, then tr-lead-management calls it, each in its own PR
after the relock.

## [0.91.0] - 2026-10-11

### Changed
- `tr_shared.testing.fixtures.tr_engine` is built by `create_async_engine_factory` (still `NullPool`)
  instead of a plain `create_async_engine` (T-46). An outage through `tr_session` now reaches the
  test typed the way it reaches a service: a lost connection (08xxx / 57P) is
  `DatabaseUnavailableError` with code `CONNECTION_LOST`, a cancelled or over-cap statement is
  `DatabaseTimeoutError`, and a failed connect is `DatabaseUnavailableError` `CONNECT_FAILED`; before,
  each was a raw `DBAPIError`. The engine also gets the factory's connect args: the request-profile
  statement cap (20 s, client-side `command_timeout`), a 3 s connect timeout, no prepared-statement
  cache, `jit` off. Integrity and data errors are unchanged.

**Consumer action:** none required. Every `tr_session` / `tr_engine` test file in gateway (24),
crm-core (12), media (27) and WAM (87) passed against this change before release. crm-core can drop
the `translated_session` engine in `test_delivery_outage_reaches_the_caller.py` for `tr_session`.

## [0.90.0] - 2026-10-11

### Added
- `UnstorableTextMiddleware` (T-43). Postgres cannot store NUL (`\u0000`) or a lone surrogate
  (`\ud800`) in text or JSONB; a request carrying one used to reach the database, fail with
  `DBAPIError` (22021 / 22P05 / 22000), and come back as a paged 500 — reads (`?search=%00`) as well
  as writes. The middleware checks the path, the query string, and the body when FastAPI would parse
  it as JSON (no content-type, `application/json`, `application/*+json`) or as an urlencoded form,
  and answers 422 `VALIDATION_ERROR` with `fields[0].type = "string_unstorable"` and the `loc`. The
  offending text is never echoed. Multipart is not inspected.
- `tr_shared.schemas.unstorable_text_location(value)` (the rule, walking str / dict keys and values /
  lists) and `reject_unstorable_text(value, label)` for Pydantic validators on multipart inputs.

**Consumer action:** shared-auth-lib's `install_standard_middleware` installs the middleware (next
shared-auth-lib release); the gateway, which has no factory, adds it by hand. Service-local NUL
checks (media `validate_no_nul`, content's `^[^\x00]*$` query pattern) move to the shared rule in
their relock commits.

## [0.89.0] - 2026-10-11

### Removed
- Log masking (T-35). `tr_shared.logging` no longer exports `safe_log_context`, `sanitize_traceback`,
  `sanitize_for_logging` or `sanitize_context`, and `configure_logging` no longer replaces the value
  of any field whose name matches `token|secret|key|auth|credential|...` with `[REDACTED]` (it hit
  `external_auth_id`, `cache_key`, `auth_provider`). Dev-phase logs carry full raw data; log an
  exception with `exc_info=True`. CI now runs `tests/unit/logging`, which it never did.

**Consumer action:** only crm-core imported the helpers; crm-core #152 removed every import and is
merged. tr-content-platform's `test_connection_urls_are_redacted_at_the_pinned_shared_lib` pins the
old redaction and is deleted in its relock commit.

## [0.88.0] - 2026-10-09

### Changed
- `assert_no_swallowed_db_errors` decides that a broad catch guards DB work by following the calls
  in its `try` body into the service's own code, not by the callee's name (T-44). A call is followed
  when the receiver's class is known: a parameter or class annotation, `self.x = X(...)` /
  `x or X(...)`, a local `x = X(...)`, a return annotation (incl. `type[X]`), a module singleton or an
  import (absolute, relative, function-local, package re-export). A Protocol method dispatches to every
  class that matches the Protocol (each method present with the same parameter names), an abstract
  method to its overrides; `self.m()` reaches sibling mixins through subclasses. A call
  that resolves to project code is judged by that code; one that resolves to nothing (a session, a
  library object) by the old name heuristic. A `*Repository` method always reaches the database.
  The failure message shows the chain (`136 via _mark_unscraped_failed -> ... -> UrlStatusService.update_url_status`).
  New `find_swallowed_db_errors(root)` returns the hits with their chains.
  Measured on all 8 services: sees 79 of the 84 catches that carry an outage re-raise (was 50).

**Consumer action:** a receiver typed `Any` (or an untyped callable) hides its reach; type it.
Services fix their new hits before relocking (crm-core 8, realty 9, WAM 2, content 2,
media 2, people-finance 1; media's `api/v1/endpoints/health.py` is a probe and gets an exemption in
its relock commit). Gateway, lead and shared-auth-lib have none.

## [0.87.0] - 2026-10-09

### Changed
- `assert_no_flattened_errors` / `detect_flattened_errors` now treat a generic SQLAlchemy catch
  (`SQLAlchemyError`, `DBAPIError`, `OperationalError`, `InterfaceError`, `DatabaseError`,
  `TimeoutError`, imported from `sqlalchemy`) as broad, the same as `except Exception`. Converting one
  into a generic 500 (`DatabaseError`, `InternalServerError`, `HTTPException(500)`) is now flagged.
  Such a wrapper hides the real error from the shared handlers and, when it echoes the exception
  text, sends SQL and bound parameters to the client in `error.detail` (found in crm-core, D6).
  Narrow catches (`IntegrityError` -> a domain error) and bare re-raises stay allowed.

**Consumer action:** none, provided tr-crm-core and tr-content-platform have merged their wrapper
removals before relocking (they held the only 27 hits fleet-wide; every other service and
shared-auth-lib has 0 new hits). Otherwise their `test_db_errors_reach_the_boundary.py` fails.

### Removed
- `LeadEvents.DELETED` (`"lead.deleted"`). Leads are closed, never deleted (lead-management #141,
  2026-10-08): the delete route, its service and the event's only publisher are gone, and crm-core
  dropped its notification consumer (#146). A test pins that the registry carries no delete event.

**Consumer action:** tr-lead-management's
`tests/unit/workers/test_lead_event_consumer_start.py` names `LeadEvents.DELETED` in its
self-published set; drop that line in the relock. No service code references the constant.

## [0.86.0] - 2026-10-07

**Upgrade at a glance** (every item is detailed below):

- `CircuitBreaker(...)`: drop `redis_client=` and `state_ttl=` (WAM, people-finance). Nothing reads
  `last_failure_time` any more (lead-management's uncalled `listing.py` helpers do; delete them).
- `IntegrationConfigClient(...)`: drop `redis_client=` if passed (no service passes it today).
- `RateLimiter`: pass at most one of `redis_client` / `redis_url` / `redis_provider`; the gateway
  replaces its `_get_redis` override with `redis_provider=`.
- Replace `hmac.compare_digest` / `secrets.compare_digest` with
  `tr_shared.security.constant_time_equals`, and add the `TID251` ban to the service's ruff config.
- Replace raw `"Retry-After"` literals with `HttpHeader.RETRY_AFTER`.
- Wire `tr_shared.alerts.alert_task_failed_permanently` where a task can fail for good
  (lead-management's `process_webhook_task` first).
- Everything else needs no consumer change.

### Changed — BREAKING: `CircuitBreaker` is per process, admits one probe, and a lost probe expires

- **One probe.** After `recovery_timeout` an open breaker admits exactly one call. It admitted two:
  the call that moved it to HALF_OPEN and the next one.
- **A lost probe expires.** A probe that never reports (`record_success`/`record_failure`) within
  another `recovery_timeout` is treated as lost and the next call becomes the new probe. Before,
  the breaker refused every call until the process restarted. Callers that hit this: WAM's bot
  client on any bot 4xx or `ReadError`, crm-core's AuthContext cache on a cache miss, the
  PropertyFinder client's 401 retry, and every 4xx path that records nothing.
- **No Redis.** `redis_client` and `state_ttl` are removed, with `last_failure_time`. Redis state
  was loaded once per process and then overwritten last-writer-wins, so it was never shared, and
  its I/O ran inside the breaker's lock, so a hung Redis queued every guarded call.
  `IntegrationConfigClient` loses its `redis_client` argument, which only fed its breaker.
- Timing uses `time.monotonic()`; `recovery_timeout` accepts a float.

**Consumer action:** drop `redis_client=` from `CircuitBreaker(...)` (WAM `whatsapp_client`,
people-finance `app/main.py`). lead-management's `listing.py` `get_circuit_breaker_status` /
`reset_circuit_breaker` read `last_failure_time`; they have no callers.

### Fixed — `APIIdempotencyMiddleware` no longer replays "never executed" answers or keeps a stuck lock

- **401, 403 and 429 are not cached.** They mean the request never ran, so the key is deleted as for
  a 5xx and a retry runs the route. A 429 under a client's key used to be replayed for 24 h
  without `Retry-After`, so every retry of a rate-limited message got the stored 429 (WAM inbound
  WhatsApp loss). 2xx, 400, 409 and 422 are still cached for the TTL.
- **The processing lock always goes.** An untyped exception or a cancelled request (`BaseException`
  around `call_next` and the body read), an answer over `max_response_size`, and a failed save of
  the completed answer each delete the key. Before, each left the lock for 24 h and every retry got
  409 `IDEMPOTENCY_CONFLICT`.
- **The lock has its own 300 s TTL** (completed answers keep `ttl`, 86400), so a killed process
  heals itself.
- A failed delete is logged instead of silently passed.

**Consumer action:** none.

### Fixed — `RateLimiter(redis_url=...)` builds a bounded, proxy-safe client; new `redis_provider`

`RateLimiter` built its client with a bare `redis.asyncio.from_url`: no socket or connect timeout,
no `ProxySafeConnection`, no keepalive. Against a Redis that accepts and never answers, `check`
never returned (measured: still waiting at 30 s), and `RateLimitMiddleware` runs on every
request. The client now comes from `build_connection_pool` with a 1 s socket and connect timeout
(`RATE_LIMIT_REDIS_TIMEOUT_SECONDS`), so a silent Redis falls back to memory within about 1 s.
A `redis_url` the pool cannot serve (`rediss://`, `unix://`) is refused at construction instead of
on the first request.

New `redis_provider`: an async callable returning a client or `None`, asked on every check. At most
one of `redis_client`, `redis_url`, `redis_provider` may be passed (`ValueError` otherwise); none
still means memory fallback only.

**Consumer action:** tr-api-gateway replaces its `GatewayRateLimiter._get_redis` override with
`RateLimiter(redis_provider=get_shared_redis_client, ...)`. Every other caller: none.

### Fixed — `DatabaseUnavailableError` survives Celery

A task that failed with `DatabaseUnavailableError` reached `task_failure` handlers, `on_failure`
and the result backend as `UnpickleableExceptionWrapper`, and a JSON result backend rebuilt it
as a plain `Exception("<class '…DatabaseUnavailableError'>(…)")`: the class and `.code` were
lost. The keyword-only `code` was not in `args`, so neither pickle nor Celery's `cls(*args)`
could rebuild it. `code` is now part of `args` and `str(exc)` is still the message alone.

**Consumer action:** none. `code=` by keyword still works. `repr(exc)` now shows the code.

### Added — `tr_shared.security.constant_time_equals`; webhook verifiers stop raising on non-ASCII

`hmac.compare_digest` raises `TypeError` when either `str` holds a non-ASCII character, so one
crafted byte in a webhook signature header turned a 401 into an unhandled 500 (and a Slack
page). `constant_time_equals(a, b)` accepts `str` or `bytes`, encodes text as UTF-8 and compares
bytes. `HMACVerifier` (PropertyFinder), `MetaWebhookVerifier` and `BayutMD5Verifier` (Dubizzle)
use it. Ruff `TID251` now bans `hmac.compare_digest` and `secrets.compare_digest` everywhere
except `tr_shared/security.py`, and CI now runs `tests/unit/webhooks`.

**Consumer action:** call `constant_time_equals` instead of `compare_digest`, and add the same
`TID251` `banned-api` entries to the service's ruff config.

### Changed — `GlobalErrorHandlerMiddleware` stops paging deliberate 503s and budgets per error code

A handled 503 that carries `Retry-After` no longer pages Slack. It is still logged as
`Handled 5xx response`. The rule is exactly "status 503 and a `Retry-After` header", so a 500,
502 or 504 that carries the header still pages, and so does a 503 without it. The
`DatabaseOutageCode` exemption stays; after this change it is what keeps the statement-timeout
504 unpaged.

The paging budget (`rate_limit` per hour) is keyed by the response's error code, falling back
to `HTTP<status>` when the body has none. It was keyed by status alone, so five harmless 503s
muted the next, unrelated 503 for the rest of the hour. The log record and the Slack message
gain nothing visible except a new `error_code` field on the log record.

**Consumer action:** none. Who stops paging depends on who sends `Retry-After`: the gateway's
503s, WAM's `WAM_UNAVAILABLE_001` and the database outage 503s do. The other raise sites of
`ServiceUnavailableError` leave `retry_after` unset and keep paging. A service opts a 503 out
of paging with `ServiceUnavailableError(retry_after=UNAVAILABLE_RETRY_AFTER_SECONDS)`.

### Added — `tr_shared.alerts`: one Slack path, and an alert when a Celery task fails for good

`alert_task_failed_permanently(webhook_url=, service=, environment=, task_name=, task_id=,
correlation_id=, error_type=)` posts one Slack alert for a task that has exhausted its retries.
It is synchronous (Celery task code is), never raises, sends no task arguments or payload, and is
budgeted per `service:task:<name>` at `TASK_ALERTS_PER_HOUR` (5) per process. Nothing alerted on
a permanent task failure before; the only Slack path in the lib was the HTTP middleware.

`SlackAlertBudget` and `slack_message` are the shared budget and Block Kit layout.
`GlobalErrorHandlerMiddleware` now uses both; its Slack payload is byte-identical to before.
Needs the `http` or `middleware` extra (httpx).

**Consumer action:** lead-management calls it from `process_webhook_task`'s permanent-failure
branch. The service-local Slack senders (crm-core `slack_alert.py`, realty `scraping/shared/slack.py`,
gateway `error_handler.send_slack_alert`) are candidates to move onto it.

### Added — `HttpHeader.RETRY_AFTER`

`Retry-After` joins the header SSOT, and the five raw `"Retry-After"` literals in the lib
(`RateLimitError`, `ServiceUnavailableError`, the error handler's paging rule, the rate-limit
middleware and dependency) now read it. `contracts/http-headers.json` is regenerated.

**Consumer action:** replace raw `"Retry-After"` literals with `HttpHeader.RETRY_AFTER` (the
gateway has three).

## [0.85.0] - 2026-10-03

### Changed — BREAKING: `install_transaction_statement_timeout` is replaced by `prepare_sync_engine`

`tr_shared.db.install_transaction_statement_timeout` is removed, with no alias.
`tr_shared.db.prepare_sync_engine(engine, *, service_name, statement_timeout_seconds)` installs
the same `SET LOCAL statement_timeout` cap together with the outage typing below, so a sync
engine can no longer end up with the cap and without the typing. It raises `ValueError` unless
the engine's pool is `OutageTypedQueuePool` or `NullPool`; `create_engine`'s default
`QueuePool` is rejected, because pool exhaustion would escape untyped.

**Consumer action:** build the engine with `poolclass=OutageTypedQueuePool` (or `NullPool`)
and replace `install_transaction_statement_timeout(engine, seconds)` with
`prepare_sync_engine(engine, service_name=..., statement_timeout_seconds=settings.database_statement_timeout_seconds)`.
realty and WAM are the callers.

**Release hazard:** compose bind-mounts the host lib checkouts into every dev container. Do not
move the host `tr-shared-lib` / `shared-auth-lib` checkouts or run
`scripts/upgrade-shared-libs.sh` until realty and WAM have adopted this release, or their dev
containers crash on import.

### Added — sync engines get the async outage contract

On an engine prepared by `prepare_sync_engine`, with psycopg2 or psycopg 3:

- A failed connect raises `DatabaseUnavailableError` (`DATABASE_UNAVAILABLE_001`). Every
  driver `OperationalError` from the connect counts: refused, DNS, connect timeout, a role over
  its connection limit, **and a wrong password**. Neither driver exposes a SQLSTATE at connect
  time, so the async rule (`OSError` or SQLSTATE class 08/53/57, which keeps a wrong password a
  paged 500) cannot be applied. On a sync engine a wrong or rotated password is therefore an
  unpaged 503 with `Retry-After`; health checks and the error logs still show it. Async engines
  are unchanged.
- A lost connection (a terminated backend, or an `08xxx`/`57Pxx` error relayed on an open
  socket) raises `DatabaseUnavailableError` (`_002`), and the next checkout gets a fresh
  connection.
- A statement over the cap (SQLSTATE 57014) raises `DatabaseTimeoutError` and logs
  `db_statement_timeout` with the statement.
- `OutageTypedQueuePool`: a checkout that waits out `pool_timeout` raises
  `DatabaseUnavailableError` (`_003`). A failed connect does not keep its pool slot.
- Everything else is unchanged: SQLSTATE 53100 stays `OperationalError`, a missing table stays
  `ProgrammingError`, and pre-ping recovery stays transparent.

One translator serves async and sync engines; it reads the SQLSTATE from `.sqlstate`, or from
psycopg2's `.pgcode`. `OutageTypedAsyncQueuePool` now derives from `OutageTypedQueuePool`.
`psycopg2-binary` joins the dev group so the integration lane runs every case on both drivers.

### Added — `set_local_statement_timeout_sql` and `DATABASE_OUTAGE_ERRORS`

- `tr_shared.db.set_local_statement_timeout_sql(seconds)` returns the
  `SET LOCAL statement_timeout = <ms>` text, for a raw driver connection that SQLAlchemy's
  listeners never see.
- `tr_shared.db.DATABASE_OUTAGE_ERRORS` is `(DatabaseUnavailableError, DatabaseTimeoutError)`,
  for an `except DATABASE_OUTAGE_ERRORS: raise` ahead of a best-effort broad catch.

### Added — guards: database errors reach the boundary

Two AST guards in `tr_shared.testing.guards`, built on the existing `Exemption` and
stale-allowlist machinery. Both scan a service's `app/` and skip `alembic` trees.

- `assert_no_swallowed_db_errors(app_root, allowlist=None)` flags an `except` handler with no
  `raise` in its own body (nested defs excluded) when it:
  - catches a generic SQLAlchemy class (`SQLAlchemyError`, `DBAPIError`, `OperationalError`,
    `InterfaceError`, `DatabaseError`, `TimeoutError`) whose name resolves by import to
    `sqlalchemy`. The same names from psycopg2, redis, kombu, the builtins or
    `tr_shared.exceptions` do not match. Narrow catches (`IntegrityError`, `DataError`,
    `NoResultFound`, `MultipleResultsFound`) stay allowed;
  - is broad (`Exception`, `BaseException`, bare) inside a `*Repository` / `*Repo` class;
  - is broad, and its `try` body makes a DB-looking call. This is a name heuristic: a
    `db`/`session`/`repo`/`uow` receiver, `*Repository`, `SessionLocal`, `get_db`,
    `execute_sql`, or `execute`/`commit`/`flush`/`scalar*`/`refresh`/`get_by_id` on any
    receiver. A call chain naming cache, redis, pipe, websocket or driver is ignored, so Redis
    and Selenium lookalikes need no exemption.

  The two broad cases do not fire when an earlier sibling handler catches
  `DATABASE_OUTAGE_ERRORS` or `DatabaseUnavailableError` and its body is a bare `raise`.
- `assert_no_flattened_errors(app_root, allowlist=None)` flags a broad handler that raises
  `InternalServerError`, `DatabaseError`, any `*InternalServerError`, or `HTTPException` with
  status 500. The shared handlers own 500, 503 and 504.

Both guards expand a module-level tuple alias (`_DB_ERRORS = (SQLAlchemyError, ...)`, annotated
or not) before applying any rule, so an alias neither hides a catch nor blocks a credit.

**Consumer action:** each service adds `tests/architecture/test_db_errors_reach_the_boundary.py`,
which calls both guards over `app/`. Exempt only health probes and proven false positives, each
with an `Exemption`. Allowlists are keyed per file, so an exempt file is exempt as a whole. On
`stage` (2026-10-03) the fleet has 153 swallowed and 80 flattened hits. Those counts match the
H2 evidence scan exactly.

## [0.84.0] - 2026-10-02

### Changed — BREAKING: `create_async_engine_factory` requires `statement_timeout_seconds`

Every engine now carries a per-statement cap chosen by the process's profile, replacing the
fixed `command_timeout=60`. Omitting the keyword is a `TypeError` when the engine module is
imported. Services pass `settings.database_statement_timeout_seconds`, which reads
`DATABASE_STATEMENT_TIMEOUT_PROFILE` (`request`, the default: 20s; `background`: 60s).
Setting the cap through `connect_args` (`command_timeout`, a `server_settings`
`statement_timeout` key in any case, or `statement_timeout` inside `server_settings.options`)
now raises `ValueError`: the keyword is the only way in. The cap is asyncpg's client-side
`command_timeout`; Postgres stops the statement when asyncpg's cancel arrives, and that cancel
crosses Supavisor. A startup `statement_timeout` never reached the backend through Supavisor in
either pooler mode, so those service-local caps were dead.

**Consumer action:** pass the keyword to every factory call, delete any service-local cap,
and `export DATABASE_STATEMENT_TIMEOUT_PROFILE=background` in every non-`api` arm of the
role dispatcher (`docker-entrypoint.sh` / `deploy.sh`) — never as a Dockerfile `ENV`.
`tr_shared.testing.role_dispatch.assert_background_roles_set_statement_profile(script)`
guards that in each service's architecture tests.

### Changed — BREAKING: `pool_class` must be the default or `NullPool`

The factory's default pool is now `OutageTypedAsyncQueuePool`. Any other `QueuePool` class
passed as `pool_class`, `AsyncAdaptedQueuePool` included, raises `ValueError`, because it
would let pool exhaustion escape untyped.

**Consumer action:** delete explicit `pool_class=AsyncAdaptedQueuePool` arguments. `NullPool`
is still accepted.

### Changed — tighter pool and connect budgets

- Pool checkout wait 10s → 2s (`DEFAULT_POOL_TIMEOUT_SECONDS`).
- asyncpg connect timeout 60s → 3s, DNS included (`DB_CONNECT_TIMEOUT_SECONDS`), for the
  engine factory and for `run_async_migrations`, whose startup stalled ~60s on an
  unreachable host.
- A pooled connection unused for 30s (`DB_IDLE_PING_AFTER_SECONDS`) is pinged on checkout
  and replaced if dead; each replacement logs `db_stale_connection_replaced`.

### Added — `install_transaction_statement_timeout` for sync engines

`tr_shared.db.install_transaction_statement_timeout(engine, statement_timeout_seconds)` caps
statements on a sync SQLAlchemy `Engine`. Its `begin` listener runs
`SET LOCAL statement_timeout = <ms>` at the start of every transaction. The setting is
transaction-scoped, so it survives transaction pooling and ends with the transaction. Postgres cancels a statement over
the cap with SQLSTATE 57014. Async engines keep the factory's cap. The helper imports no
driver; it works with psycopg 3 and psycopg2.

**Consumer action:** a sync engine deletes `-c statement_timeout=…` from its libpq `options`
and calls the helper with `settings.database_statement_timeout_seconds`.

### Added — database outages answer 503/504, not 500

The engine's `do_connect` and `handle_error` listeners translate failures at the source:
connect failures (`OSError`, SQLSTATE classes 08/53/57) and mid-request disconnects —
including an `08xxx`/`57Pxx` error a pooler relays on a socket that stays open — raise
`tr_shared.db.DatabaseUnavailableError`; a statement over its cap raises
`DatabaseTimeoutError` and logs `db_statement_timeout` with the statement. A checkout that
waits out `pool_timeout` raises `DatabaseUnavailableError` from the factory's pool. None of
these is a `SQLAlchemyError`, so service code that catches those can no longer turn an outage
into an empty result. `asyncio.CancelledError` and pre-ping recovery are left alone.

`register_exception_handlers(app)` maps them — no new call in services; it loads the DB
handlers only when SQLAlchemy is installed, so `[db]`-less consumers are unaffected:
`DATABASE_UNAVAILABLE_001` (connect), `_002` (connection lost), `_003` (pool exhausted) as
503 with `Retry-After`, and `DATABASE_TIMEOUT_001` as 504. `GlobalErrorHandlerMiddleware`
still logs these but no longer pages Slack for them.

### Added — contracts

- `tr_shared.contracts`: `UNAVAILABLE_RETRY_AFTER_SECONDS` (the one `Retry-After` value,
  shared with shared-auth-lib) and `DatabaseOutageCode`.
- `tr_shared.contracts.db_pool`: `StatementTimeoutProfile`, `DB_STATEMENT_TIMEOUT_SECONDS`,
  `DEFAULT_POOL_TIMEOUT_SECONDS`, `DB_CONNECT_TIMEOUT_SECONDS`, `DB_IDLE_PING_AFTER_SECONDS`.
- `BaseServiceSettings.DATABASE_STATEMENT_TIMEOUT_PROFILE` and
  `.database_statement_timeout_seconds`.
- `HttpHeader.REQUEST_TIMEOUT_MS` (`X-Request-Timeout-Ms`), and `contracts/http-headers.json`
  (every `HttpHeader`, generated by `scripts/export_http_header_contract.py`) for frontends.
- `ServiceUnavailableError(retry_after=)`.

## [0.83.0] - 2026-09-30

### Fixed — service-to-service calls carry the correlation id, and the secrets audit line keeps it

The staging join proof for WAM found the worker's call to crm-core served under crm-core's own
id, and the `integration_secrets_fetched` line logging `correlation_id: ""` while `task_id` was
bound, so a trace could not be followed across that hop.

- **Root cause 1:** sending the id was opt-in per client. Only `ServiceHTTPClient` read the
  bound id. `IntegrationConfigClient` sent `X-Correlation-ID` only when the caller passed
  `correlation_id=`; no caller in the fleet does, and `get_enabled_tenants` never sent it.
- **Root cause 2:** the audit line passed `correlation_id: ""` as a stdlib `extra`. Extras are
  merged after the bound context, so the empty value replaced the real id.
- New `tr_shared.http.correlation.correlation_headers()` is the one definition of how the
  bound id becomes an outbound header: the bound id gives `{"X-Correlation-ID": id}`, nothing
  bound gives `{}`. It is read on every request. `ServiceHTTPClient` (an explicit header
  still wins) and `IntegrationConfigClient` (every request goes through one `_get`) use it.
- The secrets audit line carries the bound id, or `null` when none is bound.

**Breaking:** `IntegrationConfigClient.get_config` no longer accepts `correlation_id`. No
service in the fleet passes it. Calls to third parties (PropertyFinder OAuth, HikCentral, Slack)
do not send the header.

## [0.82.0] - 2026-09-30

### Changed — request and task logs carry their fields, and one correlation id joins them

Request logs reached stdout without `duration_ms`, `status_code` or the other fields, and a
worker log never carried the id of the request that queued the task, so a LangSmith trace
could not be matched to the logs of the API and the worker that produced it.

- **Root cause of the missing fields:** the formatter `configure_logging` builds never merged
  stdlib `extra=` into the event, so every `logger.info(..., extra={...})` that goes through
  that formatter lost its fields. They are now merged, before the redaction processor, so
  extras are redacted too. **Output change for every consumer of `configure_logging`:** any
  stdlib log record with extras now carries them in the output, including third-party ones
  (for example uvicorn's `color_message`). An extra named `event` never replaces the message;
  its value is written as `extra_event` when it differs from the message.
- `CorrelationIDMiddleware` and `LoggingMiddleware` are pure ASGI (same class names and
  constructor arguments, so `install_standard_middleware` is unchanged). The id is bound with
  `bound_contextvars`: it is restored when the request ends and `service_name` is never
  wiped. `request.state.correlation_id` and the response header work as before.
- **An incoming `X-Correlation-ID` that does not match `^[A-Za-z0-9-]{1,64}$` is now replaced
  by a UUID4** instead of being trusted. Every id the fleet produces today matches
  (the gateway's `gateway-YYYYMMDD-<uuid>` included).
- **`LoggingMiddleware` logs through structlog, not a stdlib logger:** the events are
  `request_started`, `request_completed` and `request_failed` (previously the messages
  "Request started", "Request completed" and "Request failed"), carrying `method`, `path`,
  `status_code`, `duration_ms`, `correlation_id`, `tenant_id`, `client_ip` and `service` as
  event keys. Anything that patched `logging_middleware.logger` as a stdlib logger, or that
  matched the old message text, must change.
- New `get_correlation_id()` in `tr_shared.logging`.
- `create_celery_app` installs the Celery hooks in `tr_shared.celery.log_context`:
  `before_task_publish` stamps the message with the current correlation id (a new UUID4
  when there is none, as for beat, and never over an id the caller set explicitly);
  `task_prerun` clears the log context and rebinds the worker's startup context plus
  `correlation_id`, `task_id` and `task_name`; `task_postrun` restores the startup context;
  a `setup_logging` receiver runs `configure_logging`. Tasks published before this version
  carry no id and get a fresh one. Tasks run eagerly (`apply()`, `task_always_eager`) are
  part of the caller's flow: the hooks leave the caller's log context untouched.
- New in `tr_shared.contracts.headers`: `CELERY_CORRELATION_HEADER`, `CORRELATION_ID_PATTERN`
  and `is_valid_correlation_id`.
- The `middleware` and `celery` extras now depend on `structlog`.

**Breaking:** `create_celery_app` requires the keyword arguments `log_level` and `log_format`.
Each service must pass them in the same change that bumps the pin, and delete its own
`setup_logging` receiver, its per-task log-context rebinds and its correlation kwargs in
favour of `get_correlation_id()`. A test that relies on a task's log context being reset by
an eager `apply()` no longer sees that.

## [0.81.0] - 2026-09-25

### Fixed — `CacheService.get_or_set` runs the fetch at most once

One `try` wrapped the cache read, the fetch and the cache write, so a failing fetch ran twice,
and a failed write or encode after a successful fetch ran it again. For people-finance's
tenant-site lookup (an S2S call to crm-core) that doubled latency exactly when crm-core was
failing. Now a read error is a miss, the fetch runs once and its errors propagate, and a failed
write or encode is logged while the fetched data is still returned. The mock-based tests are
replaced by real-Redis ones (`tests/integration/test_cache_get_or_set.py`): a dead port for the
read failure and a read-only ACL user for the write failure.

The write now goes through `set()`, so `max_value_bytes` (default 1 MB) applies to `get_or_set`
too: an oversized value is logged and returned, not cached. Before, it was written unchecked.

### Added — shared test helpers (`tr_shared.testing`)

- `record_statements()` / `describe_statements()`: counts every SQL statement sent while the
  block runs, on the `Engine` class, so per-request engines and sync paths are counted too.
  Nothing is filtered: the crm-core list budgets measured no SAVEPOINT/RELEASE.
  `tr_statements` wraps it as a fixture for services that load `tr_shared.testing.fixtures`.
- `assert_session_dependencies_are_function_scoped(app, dependencies)`: the route scan that eight
  services each copied, duck-typed so the package still imports without FastAPI.
- `assert_no_server_default_primary_keys(*metadata)`: names every primary-key column that
  carries a `server_default`, the one thing that stops a flush from batching.

### Added — `tr_shared.db.UUIDPrimaryKeyMixin`

`BaseModel.id` now comes from this mixin (client `uuid.uuid4`, no `server_default`), so module
bases that need their own `DeclarativeBase` (crm-core) reuse one definition instead of
re-declaring `id`. No schema change for `BaseModel` tables.

## [0.80.0] - 2026-09-20

### Fixed — a pooled Redis connection reset by the proxy while idle no longer turns the next read into an error

Railway's public TCP proxy resets idle client legs (observed after ~84 min). asyncio reports a
reset through `reader.set_exception()`, not EOF, so redis-py 7.4's checkout check
(`stream.at_eof()`) stays blind and the next write hits a closed transport: `RuntimeError:
unable to perform operation on <TCPTransport closed=True …>; the handler is closed` under
uvloop (what every `uvicorn[standard]` service runs), `TypeError`/`AttributeError` on CPython
≤ 3.13.9 (redis-py #4287). None of those match `retry_on_error`, so the command failed
outright — `CacheService` reported a miss and crm-core rebuilt the auth context from Postgres
(1.0–1.5 s) once per dead pooled socket.

- `tr_shared.redis.connection.ProxySafeConnection` is now the `connection_class` of every pool.
  Two guards, both raising redis's `ConnectionError`, which the existing machinery already
  reconnects on:
  - **checkout** — `can_read_destructive()` raises when the transport is closing or the reader
    carries an exception; `ConnectionPool.ensure_connection` replaces the socket before the
    command is sent (no failed write, no retry sleep, no error log).
  - **write** — `_send_packed_command()` mirrors redis-py PR #4288 (merged 2026-08-28, in no
    release up to 8.1.0) for a socket that dies between checkout and write; this path goes
    through `Retry` (0.2 s first backoff). `tests/unit/redis/test_upstream_shim_still_needed.py`
    fails with deletion instructions once the pin carries the upstream fix.
- Real TCP keepalive: `socket_keepalive_options` idle 60 s / interval 10 s / count 3, limited to
  the constants the platform defines (macOS lacks `TCP_KEEPIDLE`; an unknown option makes
  redis-py close the connection at connect). `socket_keepalive=True` alone was inert — the OS
  default idle is 7200 s. Whether probes also stop the proxy's idle timer is confirmed by soak
  on staging, not by this release; the guards make dead sockets harmless either way.
- URLs must be `redis://`. `rediss://` and `unix://` make `ConnectionPool.from_url` inject
  their own `connection_class`, silently dropping the guards, so the builder raises `ValueError`.

### Changed — one pool builder

`tr_shared.redis.pool.build_connection_pool(url, *, max_connections, socket_timeout,
socket_connect_timeout, decode_responses)` replaces the two identical inline
`ConnectionPool.from_url(...)` blocks in `StandardRedisAdapter.initialize()` and
`get_redis_client()`. Each call site's kwargs are unchanged and pinned by
`tests/unit/redis/test_pool_builder.py` (`get_redis_client` still passes
`socket_connect_timeout` as both timeouts).

Guards: `tests/unit/redis/` (now in CI scope) and `tests/integration/test_redis_proxy_reset.py`,
which resets a real Redis connection through a test-owned TCP relay (RST, not FIN) under both
asyncio and uvloop.

## [0.79.0] - 2026-09-16

### Changed — `BaseModel.id` is client-generated; `server_default` removed (BREAKING for raw SQL)

`BaseModel.id` is now `mapped_column(UUID, primary_key=True, default=uuid.uuid4)` with no
`server_default`. Previously it was `server_default=text("gen_random_uuid()")` and nothing else.

Why: SQLAlchemy's insertmanyvalues must correlate `INSERT ... RETURNING` rows back to the
objects a flush is populating. A server-generated UUID gives it nothing to correlate on, so
every unit-of-work flush of N new rows of one model degraded to N single-row INSERTs — on a
pooler one region away, two round trips per row, in every service. A primary key with a
client-side default is its own sentinel and batches into one multi-row INSERT. Keeping
`server_default` alongside `default=` does **not** work: SQLAlchemy never treats a PK that
carries any `server_default` as a sentinel (`sql/schema.py`, `_sentinel_column_characteristics`),
which is why the ticket's original one-liner was rejected by the test.

What changes for consumers:

- `obj.id` is still `None` until flush — the default is a flush-time Core default, not an
  `__init__` default — so "not yet persisted" checks keep working.
- Only rows with the same set of populated attributes batch together; a flush still splits
  on heterogeneous parameter sets (e.g. one row with `country_code=None`). Explicit ORM bulk
  inserts (`session.execute(insert(Model), rows)`) are unaffected either way.
- Every service runs Alembic with `compare_server_default=True`, so the next autogenerate
  proposes dropping `DEFAULT gen_random_uuid()` on every `id` column. **Apply it** — the
  database default is being removed on purpose so model and schema agree. Raw SQL that
  inserts into a `BaseModel` table must supply `id` (`gen_random_uuid()` inline is fine);
  historical migrations that omit it run before the drop and stay valid.

Guards: `tests/unit/db/test_base.py::TestIdColumn` (unit lane, now in CI scope) and
`tests/integration/test_insert_batching.py` (real Postgres, statement-counted).

## [0.78.1] - 2026-09-15

### Fixed — `tr_shared.config` importable again without the `[db]` extra

0.78.0 had `config/base.py` import the pool defaults from `tr_shared.db.session`; importing
anything under `tr_shared.db` loads SQLAlchemy, so a consumer without the `[db]` extra
(shared-auth-lib pins `[http,logging]`) failed at pytest collection — `tr_shared.testing` is
a `pytest11` entry point and reaches `tr_shared.config` — with
`ModuleNotFoundError: No module named 'sqlalchemy'`.

`DEFAULT_POOL_SIZE`, `DEFAULT_MAX_OVERFLOW` and `DEFAULT_POOL_KWARGS` now live in
`tr_shared.contracts.db_pool` (pure Python); `db.session` and `config.base` both import
from there. `tr_shared.db.DEFAULT_POOL_KWARGS` is still exported. Import the two sizing
constants from `tr_shared.contracts.db_pool`, not from `tr_shared.db.session`.

Guard: `tests/config/test_import_surface.py` imports `tr_shared.config` and
`tr_shared.testing` in a subprocess that forbids `sqlalchemy`/`asyncpg`.

## [0.78.0] - 2026-09-15

### Changed — `create_async_engine_factory` keeps a client-side connection pool (BREAKING default)

The factory's default pool class is now `AsyncAdaptedQueuePool` (was `NullPool`), with
`DEFAULT_POOL_KWARGS = {pool_size: 2, max_overflow: 8, pool_timeout: 10, pool_recycle: 300}`
applied to any queue pool and overridable key by key. `pool_pre_ping` is no longer set.

Why: with the database one region away from the services (~75 ms RTT), `NullPool` paid a
TCP + TLS + SCRAM handshake and asyncpg's type introspection — six or so round trips —
before the first statement of every request. Pre-ping under asyncpg in pgbouncer mode is
`BEGIN` + `fetchrow(";")` + `ROLLBACK` on every checkout (four round trips, invisible to
cursor-level instrumentation), which is most of what pooling saves; `pool_recycle=300`
bounds a connection's idle time under cloud NAT idle timeouts and stands in for it.

Sizing: Supavisor caps pooler clients per project (200 on the smallest compute), and
every process that owns a pool counts — each uvicorn worker and each Celery prefork
child, ~52 engines fleet-wide. `pool_size=2` is the resting cost (~104). `max_overflow=8`
is burst room released on return: one API process can hold 10 checkouts, so two uvicorn
workers absorb the CRM board's 20 parallel page fetches without queueing; a prefork child
runs one task at a time and never approaches it. `BaseServiceSettings.DATABASE_POOL_SIZE`
/ `DATABASE_MAX_OVERFLOW` defaults now mirror the factory (`5`/`10` → `2`/`8`) — a
service that forwards them and a service that passes nothing get the same pool. Grow the
compute tier (Small = 400 clients) before growing `pool_size`.

`pool_recycle=300` was checked against the pooler, not assumed: a client connection idle
for 310 s on port 6543 was still alive.

Prefork safety: the factory records every engine it builds, and `create_celery_app` now
connects `worker_process_init` → `dispose_engines_after_fork()` (`dispose(close=False)`
on each), so a forked child never reuses a socket its parent checked in. With `NullPool`
that hazard could not exist; with a pool it must be handled, and it is handled once here
rather than in eight `celery_app.py` files.

Consumer impact on relock:
- **Integration suites that reuse the service's engine across tests need one event loop
  for the whole session** — set `asyncio_default_test_loop_scope = "session"` and
  `asyncio_default_fixture_loop_scope = "session"` in `[tool.pytest.ini_options]`. A
  pooled asyncpg connection is bound to the loop that opened it; under per-test loops
  the lane fails with "Event loop is closed" (measured on tr-lead-management: 159 errors
  → 320 passed with the session scope). Do not add a `NullPool`-under-test branch to
  production code.
- Services that already passed `pool_class=AsyncAdaptedQueuePool` with their own sizing
  (tr-crm-core, tr-people-finance) can drop the override and the `Environment.TEST`
  branch.
- `pool_class=NullPool` still works and takes no sizing (migration runner, fixtures).

## [0.77.0] - 2026-09-11

### Removed — the six unused `tr_shared.db.migrations` DDL helpers (BREAKING)

Every symbol below shipped in 0.12.0 for the tr-be-admin-panel PR #87 migration
series. That service was merged into tr-crm-core's admin module and retired; the
squash collapsed its chain into a single baseline that creates tables directly, so
the "alter a populated table safely" patterns these encode lost their only caller.

A full local grep across **all 35 org repos** (not `gh search code`, which is
proven to produce false negatives) found zero references outside tr-shared-lib
itself and the defunct tr-be-admin-panel. Removed outright rather than deprecated —
no shims, no `@deprecated` wrappers.

- `add_fk_deferred(op, ...)` and `CrossSchemaFKError`
- `add_check_constraint_deferred(op, *, table, schema, constraint_name, predicate)`
- `concurrent_index_context(op)`
- `dedup_with_table_lock(op, *, table, schema, partition_by, order_by, ...)`
- `UNDELIVERED_EVENTS_COLUMNS`

Three modules are gone with them — `db/migrations/constraints.py`,
`db/migrations/concurrent_index.py` and `db/migrations/dedup.py` held nothing else.
`UNDELIVERED_EVENTS_COLUMNS` was a constant in `db/migrations/bootstrap.py`, which
survives for `bootstrap_schema_and_version_table`. `__all__` entries were removed
from **both** `tr_shared.db` and `tr_shared.db.migrations`.

**Migration:** nothing to do — no live service imports any of these. A migration
that still needs the NOT VALID + VALIDATE or LOCK TABLE + CTE pattern should inline
the SQL in the revision that needs it, where it is reviewable next to its table.

### Added
- **`PortalSlug.CALCOM`** + its `PORTAL_REGISTRY` entry (`"calcom"`, display name
  `Cal.com`, connectable, not a listing portal, not externally publishable), and the
  `CAL_COM_PLATFORM_NAME` legacy alias re-exported from `tr_shared.integrations`.
  The derived collections pick it up automatically; no migration accompanies it,
  because `platform_name` is an unconstrained `VARCHAR(100)`.

## [0.76.0] - 2026-09-09

Adds one S2S path builder and its two models. Additive to relock for seven services;
**tr-content-platform must relock in the same PR as the route it declares** — see
Migration.

### Added
- **`listing_internal.apply_for_owner()`**, plus `ApplyForOwnerRequest` and
  `ApplyForOwnerResponse`, for
  `POST /api/v1/listing/internal/listings/owner-sheet/apply-for-owner`.

  tr-crm-core links a directory person to a CRM user on invite and on merge; the
  listings that person owns are written by tr-content-platform. That crossing is S2S,
  so both sides need one declaration of the path and the body. The alternative —
  hardcoding the path in the caller — was accepted once before for
  `resolve-sheet-owners` and its cost is on record: the path is invisible to the drift
  test covering its siblings, so a rename 404s silently.

  The path sits under `LISTINGS_BASE_PATH`, so tr-content-platform's existing
  `test_internal_s2s_contract_drift.py` resolves it to the same router as its six
  siblings with no new contract root.

- **`SheetOwnerName`** — a trimmed, 1–255 character string. That is
  `auth_directory_mention.source_key`'s own `String(255)`, trimmed the way crm-core
  stores it, so a name that validates is a name that could be a mention.

### Notes
- `ApplyForOwnerRequest.names` is a **list**, not one name. A directory merge repoints
  mentions by `person_id` and leaves `source_key` alone, so one person legitimately
  answers to several sheet aliases and every one of them may own listings.
- `ApplyForOwnerResponse.sheet_enabled` carries no default. Zero listings written has
  three causes — no sheet, a sheet that does not name this person, and listings that
  already had an owner (D19) — and the caller has to tell them apart.

### Migration
No consumer code changes. Seven services relock in the ordinary
`chore/upgrade-shared-libs` branch.

**tr-content-platform is the exception.** Its drift test asserts that every exported
path builder is mounted by the provider, so relocking it *before* the route exists
turns its suite red on a true statement — the contract declares a path nobody serves.
Its relock and its new route must land in one PR.

shared-auth-lib's internal `tr-shared-lib` pin moves to `v0.76.0` and needs its own tag
in the same release: uv honours a git dependency's own `[tool.uv.sources]`, so a
mismatch aborts the relock with `conflicting URLs for package tr-shared-lib`.

## [0.75.0] - 2026-09-07

Tightens a production-only validator. Additive to relock; **no consumer code change
needed**, but see Migration — it can refuse a boot that 0.74.0 allowed.

### Changed
- **`BaseServiceSettings.validate_production_config` now rejects any `CORS_ORIGINS`
  entry that is not `https://`, in production only.**

  Two separate guards existed and neither covered this: the CORS check looked only for
  `*`, and the localhost check covered only `REDIS_URL`, `CELERY_BROKER_URL` and
  `DATABASE_URL`. Nothing rejected a localhost *origin*. Every service sets
  `allow_credentials=True`, so a surviving `http://localhost:3000` in a production
  allowlist is a standing trust grant to anything running on a signed-in user's machine.

  The rule is by scheme, not a loopback allowlist: `localhost`, `127.0.0.1`, `[::1]` and
  a plain-http LAN host are the same mistake, and a list of spellings goes stale.

- **`_cors_origin_list()`** added alongside `get_cors_origins()`. It normalises both
  shapes the field arrives in: seven services keep the comma-separated string, while
  tr-content-platform redeclares `CORS_ORIGINS` as `str | list[str]` and parses
  CSV-or-JSON in a `mode="before"` validator, so this model validator sees a real list
  there. `get_cors_origins()` assumes the string and raises `AttributeError` on that
  shape — a check built on it would have silently skipped the one service whose
  deployed value is a JSON array. `get_cors_origins()` itself is unchanged.

### Migration

**Nothing to do today.** Verified 2026-09-07: all eight app projects on Railway have
exactly one environment, `staging`. No service anywhere runs `ENVIRONMENT=production`,
so this validator cannot fire yet, and no existing test in the fleet pairs a production
config with a non-https origin.

**Before the first production cutover**, six services must have their localhost origins
removed from `CORS_ORIGINS` or they will refuse to boot — which is the point, and is the
`loud beats silent fail-open` rule the root CLAUDE.md states for Railway variables:

| Service | Non-https origins carried today |
|---|---|
| tr-api-gateway | `http://localhost:3000`–`3004` |
| tr-crm-core | `http://localhost:3000`, `:3001` |
| tr-content-platform | `http://localhost:3000`–`3004` |
| tr-lead-management | `http://localhost:3000`–`3004` |
| tr-media-service | `http://localhost:3000`–`3004` |
| tr-people-finance | `http://localhost:3000`, `:3001` |

tr-realty-data-hub and tr-whatsApp-marketing-agent set no `CORS_ORIGINS` at all and are
unaffected. Staging keeps its localhost entries — local frontend development against a
deployed API is exactly why they exist, and only production is gated.

## [0.74.0] - 2026-09-03

Additive. No consumer changes required to relock; two are required to *use* it.

### Added
- **`BedroomCount` in `tr_shared.contracts.bedrooms`**, exported from
  `tr_shared.contracts`. `studio | 1 | 2 | 3 | 4 | 5 | 6 | 7+`.

  It was declared in `tr-content-platform`'s `listing` module, but the `cms`
  module needs the same vocabulary and the two modules deliberately do not
  import each other — a landing page keys its `room_types` JSONB and spells its
  `property_types[].unit_types` with bedroom counts, and had invented two more
  encodings (`bed1`..`bed7plus`, and the display labels `1 Bedroom`..`7+
  Bedroom`) to do it. Same reasoning that put `Emirate` here: owned by one
  service is not a reason to declare it there when a second consumer has to
  agree on the values.

  `listing` re-exports it from `core.enums`, so no listing call site changes.
  `STUDIO_BEDROOMS` stays in `listing` — it is that module's storage encoding
  for an integer column, not part of the wire vocabulary.

- **`GLOSSARY["bedroom_count"]`**, recording the two retired encodings so
  re-introducing `bed1` or `1 Bedroom` as a member fails the drift guard.

- **`BaseAPIException(..., extra={...})`**, splatted into the canonical `error`
  object by `to_dict()` and by `base_api_exception_handler`.

  Structured detail had nowhere to go, so callers flattened it into the message
  instead: cms's landing-page publish validation did
  `"; ".join(e["message"] for e in errors[:5])`, which truncated at five and
  left the frontend a string it could not attribute to a field. `extra` is the
  same mechanism `build_error_envelope` already had — the handler just never
  passed anything to it.

  `extra` is now in `_REQUIRED_ATTRS`, so a subclass that skips
  `super().__init__` still fails loudly rather than reaching the handler
  without the attribute.

## [0.73.0] - 2026-09-01

Minor, but **breaking for every consumer**: `create_celery_app` gains a required
`default_queue` argument. All 8 services must pass it in the same change that
relocks, or they fail at import. That is deliberate — the alternative is a
default that is silently wrong.

### Fixed
- **`create_celery_app` no longer derives queue routing from `SERVICE_NAME`.**
  It built `task_routes = {f"{service_name}.*": {"queue": f"{service_name}_tasks"}}`,
  and every service reads `SERVICE_NAME` from an env var Railway sets to a
  human-readable display label. tr-media-service ran in production with
  `{'Media Service.*': {'queue': 'Media Service_tasks'}}` — a rule matching no
  task name, naming a queue no worker drained. tr-realty-data-hub had the same
  shape with hyphens. Both were inert, and neither broke anything visibly:
  media's tasks still ran because each `@task` carries its own `queue=`, which
  outranks `task_routes`. The route was dead config that looked live.

  Routing is now explicit via `task_namespace`, and **omitted entirely when not
  given**. A service whose tasks span several prefixes (realty has `dld`,
  `owner`, `scraping`) routes them itself rather than receiving a guess.

- **`task_default_queue` is now required and validated.** Left unset it is
  Celery's built-in default, the literal string `celery`. All nine services share
  one broker DB, and the gateway's worker subscribed to that name — so an
  unrouted task from any of five services was consumed by the *gateway* and
  discarded as unregistered. Silent at both ends, and the same shape as the
  zombie Listing Service incident in August.

  Names are checked against `^[a-z][a-z0-9_]*$`. The charset is measured, not
  chosen: of the 26 distinct queue names in live fleet use on 2026-09-01, 25
  match. The one that does not is the phantom queue above. A whitespace-only
  check was tried first and was too narrow — it catches `Media Service_tasks`
  and passes `tr-realty-data-hub_tasks`.

### Added
- **`tr_shared.testing.celery_topology`** — the shared body of the queue/route
  guards, so services call it instead of copying it. Two services had already
  copied an earlier version and diverged; one parsed only `-Q` and therefore read
  an empty queue set on the service using `--queues=`, then asserted successfully
  over nothing.

  It resolves the start-command file (`deploy.sh`, then `docker-entrypoint.sh`)
  and reads all three spellings in live use — `-Q a,b`, `--queues=a,b`, and
  `-Q "${VAR}"` — joining backslash continuations first, because media's worker
  command splits `celery … worker` and `--queues=` across two physical lines.

  **It raises rather than returning an empty set** when a worker line is present
  but unparseable, or when no file starts a worker. An empty set satisfies every
  assertion written over it, which is precisely how the copied guard stopped
  guarding.

## [0.72.0] - 2026-08-31

Minor: changes the transport configuration of every worker in the fleet.

### Fixed
- **`create_celery_app` now enables TCP keepalive on the broker connection.** A
  worker whose broker socket goes half-open was previously unable to notice: it
  sat blocked in `BRPOP` forever, consuming nothing, raising nothing.

  This was not obviously missing because kombu already sets redis-py's
  `health_check_interval` (default 25s), so connection health *looks* handled.
  It is not, for the one state that matters — redis-py pings before issuing a
  command on a pooled connection, and a blocked `BRPOP` has no command pending.
  For the same reason `broker_connection_retry` never fires: it needs a raised
  error, and a half-open socket raises nothing. TCP keepalive is the only
  mechanism that acts on an already-blocked socket, and it is off by default.

  `socket_keepalive` alone is nearly inert (Linux defaults `TCP_KEEPIDLE` to
  7200s), so `socket_keepalive_options` is set too: detection now takes ~90s
  instead of never. Constants are looked up per platform — macOS has no
  `TCP_KEEPIDLE` — and an absent one is skipped rather than guessed.

  Found via tr-api-gateway, whose worker lost its broker connection at
  2026-08-29 02:52 UTC and stayed dead for 2.6 days while `inspect()` reported
  it healthy the whole time — the control channel is a separate pub/sub socket
  and reconnected normally. Beat published 2/min into a queue nobody drained;
  it reached 7,561. Nothing in any service's code was wrong.

- **The result backend gets the same treatment** (`redis_socket_keepalive`,
  `redis_retry_on_timeout`, `redis_backend_health_check_interval`). It is a
  separate connection that `broker_transport_options` does not reach, and it
  had its own frozen socket in the same incident.

- **`extra_config["broker_transport_options"]` is now merged, not swapped.**
  `conf.update` replaces the whole dict, so a service adding one unrelated
  option would have silently dropped the keepalive settings above and reopened
  the failure they exist to prevent. A caller can still override a specific key
  deliberately.

### Notes
- `broker_connection_retry=True` was briefly added here and then removed: a
  mutation test showed removing it changed nothing, because it is already
  Celery's default. `broker_connection_retry_on_startup` still needs setting
  (Celery defaults it to `None`).
- Consumers pick this up only on a tag + relock; the tag is a deliberate human
  step, and nothing in the fleet changes until it is cut.

## [0.71.0] - 2026-08-29

Minor, not a patch: two new public modules. `0.70.1` was already taken by the
shutdown fix on this branch, and the tag must mirror the `version` field.

### Added
- **`tr_shared.events.group_health`** — `consumer_group_health(client, stream, group,
  *, block_ms)`, the one correct way to read a consumer group's liveness and backlog.
  Written here because it was written twice in tr-crm-core and read wrong three ways:

  - `lag` is reported by Redis as *present and nil* whenever it cannot reconcile
    `entries-read` — after any `XDEL` past the group's read position, or for a group
    created at a mid-stream id. redis-py surfaces that as `None`, so
    `int(group.get("lag", 0))` raises `TypeError`: the `.get` default never fires
    because the key **is** there. `lag` is now `int | None` and is never coerced —
    unknown and zero are different answers.
  - Liveness comes from per-consumer `idle`, not from `consumers > 0`, which counts
    registrations rather than processes.
  - `inactive` is deliberately never read. Redis >= 7.2 defines it as time since the
    last *successful* read, so it is `-1` before a consumer's first read and grows
    without bound for a healthy consumer on a quiet stream.

  Only `RedisError` and `OSError` are caught (they do not share an ancestor — both
  clauses are load-bearing). A `TypeError` from the helper's own arithmetic propagates,
  because reporting our bug to ops as "the consumer is down" is what sent the last
  investigation the wrong way.

- **`tr_shared.events.supervisor`** — `run_supervised_consumer(get_consumer, *, setup,
  teardown, logger)`. The SIGTERM/SIGINT scaffolding existed character-for-character in
  four modules across two repos, and exactly one had a test pinning the call: deleting
  `_install_shutdown_handlers(...)` left crm-core at 1414 passed and lead-management at
  2 passed. Two hooks and no more — a third would mean the helper is being shaped by one
  awkward call site.

### Changed
- **A cleanly stopped `EventConsumer` now deregisters itself** (`XGROUP DELCONSUMER`),
  so `XINFO CONSUMERS` stops listing processes that no longer exist. Previously `stop()`
  issued no deregistration and `_sweep_zombie_consumers()` only ran at `connect()` with a
  24h idle floor, so every stopped consumer stayed counted forever.

  It runs in `start()`'s `finally`, **not** in `stop()`, and over its own short-lived
  client. `stop()` is called from a signal handler while `_claimer_loop` is still in
  flight and it closes the shared client, so a `DELCONSUMER` there would race the claimer
  and have nothing left to run on. `stop()` is unchanged.

  Skipped when the consumer still holds pending entries. The empty-PEL check is not a
  TOCTOU: the lib uses `XAUTOCLAIM` exclusively, and `XAUTOCLAIM` assigns to the
  *calling* consumer, so a sibling replica can only move entries out of ours, never in.
  A deregistration failure is logged and never blocks shutdown.

## [0.70.1] - 2026-08-27

### Fixed
- **A clean consumer shutdown no longer logs an ERROR traceback, reconnects, and
  sleeps 5 seconds.** `EventConsumer.stop()` sets `_running = False` and then
  closes the socket while `_consume_loop` is parked in `xreadgroup(block=…)`. The
  read raised `redis.ConnectionError`, and the handler treated it as a fault: it
  logged via `logger.exception`, tore down and **re-opened** the connection it had
  just closed, then `await asyncio.sleep(5)` before `while self._running` finally
  noticed it should stop.

  Measured on a live consumer: signal at `14:48:21.807`, ConnectionError at
  `14:48:21.818`, process exit at ~`14:48:27`. Effectively the whole ~6s of every
  consumer shutdown in the fleet was that sleep — on all four crm-core /
  lead-management consumers, on every deploy.

  Both loops now treat a failure raised while `not self._running` as the expected
  end of a shutdown and break quietly. The running path is untouched: a real Redis
  blip still logs `Redis connection error` at ERROR and still reconnects, which is
  covered by its own test so the fix cannot widen into silencing an outage.

  Note for anyone reading old logs: before this version, `Redis connection error`
  meant *either* a genuine connection loss *or* a completely normal shutdown, with
  nothing to tell them apart.

  **Deliberately not guarded:** `_consume_loop`'s trailing
  `except Exception: logger.exception("Unexpected error in consumer loop")` keeps its
  ERROR log and its 1s sleep even during a shutdown. Only `redis.ConnectionError` was
  ever observed on that path, and that branch is the "I do not know what this is"
  case — silencing it while `not self._running` would hide a genuine shutdown bug for
  a second of saved teardown. If a shutdown is ever seen surfacing there, guard it
  then, with the failure in hand.

## [0.70.0] - 2026-08-24

### Added
- **`Emirate` — the seven emirates, promoted to `tr_shared.contracts`.** The enum
  was owned by tr-content-platform (`listing/core/enums.py`), where it
  CHECK-constrains `listing_listings.uae_emirate` and is registered as a mirrored
  vocabulary. tr-crm-core now stores an emirate on the tenant's company profile
  too, so the choice was to promote it or let a second service declare its own —
  which would have been a third spelling of a vocabulary the fleet already
  enumerates, guards, and mirrors by hand in
  `tr-crm-frontend/lib/constants/emirates.ts`.

  Same reasoning and same shape as `PortalSyncStatus` in
  `contracts.s2s.listing_internal`: being owned by one service is not a reason to
  declare it there once a second service has to agree on the values. Values are
  unchanged, so the vocabulary snapshot and the frontend mirror are untouched.

  **Only the vocabulary moved.** `PERMIT_REQUIRED_EMIRATES` is a listing business
  rule, and `normalize_emirate` / `split_emirate_region` exist to absorb what
  specific portals emit (Bayut puts Al Ain at breadcrumb depth 1, PropertyFinder
  writes `abu_dhabi`). Both stay in tr-content-platform with the reasons that
  produced them — `contracts/` is declarations only.

  Adding or removing a member still requires a forward migration in
  tr-content-platform to regenerate the CHECK constraint, plus a frontend mirror
  update.

> **Note:** `0.69.0` was tagged and consumed (shared-auth-lib pins it) without a
> CHANGELOG entry. Left as-is rather than reconstructed after the fact.

## [0.68.0] - 2026-08-22

### Added
- **`VaultService` — the Supabase Vault write path.** `tr_shared.vault` owned only
  the startup read path (`resolve_vault_secrets`); anything needing to *store* a
  secret had to re-implement `vault.*` SQL locally. `VaultService` adds
  `create_secret` / `read_secret` / `update_secret` / `delete_secret` with the
  session injected by the caller, so the write joins the caller's transaction.
  A named create deletes any stale row of that name first — `vault.secrets.name`
  has a real unique constraint, so a partial write would otherwise block every
  later store under that name with an unhandled `IntegrityError`.
  Timeout is a constructor parameter (`timeout_seconds`, default 5.0), not a
  settings read: a shared library cannot see a service's own config. A timeout
  raises `ServiceUnavailableError` and leaves the session unusable — roll it back.
  Errors are the generic `tr_shared` types and codes.
  `resolve_vault_secrets` is unchanged; its contract stays "startup is never blocked".

## [0.67.0] - 2026-08-21

### Changed
- **BREAKING — an unhandled event type is now acked, not dead-lettered.** One stream
  feeds every consumer group, so most events are not a given group's. Dead-lettering
  them filled the capped DLQ and pushed out real failures: on staging, 4,000 of the
  4,000 newest entries were "No handler registered" and none was a real failure. The
  DLQ still takes malformed payloads, handler exceptions and exhausted retries.

### Removed
- **BREAKING — `EventConsumer.register_ignored()`.** It made each consumer list the
  events it did *not* handle, which no one can keep correct. Now that unhandled types
  are acked by default it does nothing, so it is deleted rather than kept as a no-op.
  Drop the call; no replacement.

## [0.66.3] - 2026-08-17

### Fixed
- **`exc_info=True` was silently dropped in JSON/production logs** —
  `configure_logging`'s `ProcessorFormatter` was built with the legacy
  singular `processor=renderer` kwarg, which only runs the renderer itself
  and never a traceback processor. Every `logger.error(..., exc_info=True)`
  fleet-wide rendered as the literal `{"exc_info": true, ...}` in JSON output
  instead of a real traceback — production debugging had to reconstruct root
  causes from message context alone. Confirmed dev/text output
  (`ConsoleRenderer`) was unaffected; this was a JSON-path-only defect.
  Fixed by switching to the current `processors=[...]` list API:
  `remove_processors_meta` (strips internal `_record`/`_from_structlog` keys)
  → `format_exc_info` (JSON path only — renders a plain-text `exception`
  field; `dict_tracebacks` was considered and rejected, it leaks frame
  locals by default) → the renderer.

### v0.66.2 is a dead tag — do not pin to it
`v0.66.2` exists on this repo and will never be deleted (tags are frozen, see
root `CLAUDE.md`'s Upgrading Shared Libs section), but it points at `0c3f7da`
— the same commit `v0.66.1` points at. It was cut against a feature branch's
tip (`fix/hikcentral-attendance-probe-time-format`, not yet merged to `main`)
before the exc_info fix above had even been committed, so it contains
**neither** the fix nor anything past `v0.66.1`. Same failure shape as
`v0.65.0` below: discovered before any consumer relocked against it. Use
`v0.66.3` or later.

## [0.66.1] - 2026-08-17

### Fixed
- **`hikcentral_probe_attendance` sent `beginTime`/`endTime` as epoch-millisecond
  integers** — the live device rejects this with `"Incorrect request parameter.
  [beginTime parameter error]"`, misclassified as `HIKCENTRAL_LICENSE_001`
  ("unlicensed") since the probe treats any non-`"0"` response code as a license
  failure. Confirmed against a real device: credentials/HMAC were valid the
  whole time, only the payload shape was wrong. Both fields are now strings,
  matching tr-people-finance's `hikcentral_query_window()` — the proven-working
  production caller of this same `/api/attendance/v1/report` endpoint —
  including its literal `" 04:00"` offset suffix (space, no `+`).

## [0.66.0] - 2026-08-16

### Fixed
- **SSRF guard added to `integrations/hikcentral.py`'s connect-time probes**
  (`hikcentral_get_version`, `hikcentral_probe_attendance`). Both made outbound
  HTTP calls to a tenant-admin-supplied `base_url` with zero address validation
  — found in adversarial security review of tr-crm-core#58/tr-people-finance#41,
  both consumers of this module. `_assert_safe_hikcentral_host` now resolves the
  host and rejects loopback, link-local (169.254.0.0/16 — cloud metadata, the #1
  SSRF target), multicast, and reserved/unspecified addresses before any request
  is issued. RFC1918/private-LAN ranges are deliberately still allowed —
  HikCentral devices are on-prem hardware, blocking private ranges would break
  the actual feature.

### v0.65.0 is a dead tag — do not pin to it
`v0.65.0` exists on this repo and will never be deleted (tags are frozen, see
root `CLAUDE.md`'s Upgrading Shared Libs section), but it points at
`b17568a` — a lockfile/formatting-only commit that **predates** the SSRF fix
above. It was cut by mistake against `main`'s tip before the fix branch had
been merged, discovered only when a consumer's relock produced a version
conflict with `shared-auth-lib`'s own pin. The fix was then properly merged to
`main` and re-tagged as `v0.66.0` — that is the first version that actually
contains it. If you're reading tag history and `v0.65.0` looks like the
natural pin, it is not: use `v0.66.0` or later.

## [0.63.0] - 2026-08-15

### Added
- **`TR_MIGRATIONS_SKIP_MERGE_CHECK`** — an explicit, opt-in escape hatch for
  `assert_migrations_are_merged` (`db/migrations/merge_gate.py`). A genuinely
  private, single-developer dev-tier database (e.g. a per-service Supabase
  project nobody else's checkout points at) is not the shared-mutable-state
  case the merge guard exists for, but its DSN is a real remote host, so
  `is_local_dsn` cannot recognise it — every history-writing `alembic
  upgrade`/`downgrade`/`stamp` against it was blocked until the revision
  existed on `origin/stage`, which forces a "push to the integration branch
  before you can test locally" ordering that doesn't fit a feature-branch
  workflow.

  Setting the flag skips the git comparison for that run. Mirrors
  `AUTH_LIB_DEV_MODE_BYPASS`'s (shared-auth-lib) own double-guard shape on
  purpose: the flag alone is not enough — `ENVIRONMENT` must also read as
  `development` or `test`, so a leftover flag is inert anywhere
  staging/production loads its real config, and every skip prints a warning
  naming the (redacted) DSN host so it is never silent. Read from
  `os.environ` directly rather than a settings object — the module has no
  framework dependency today, and importing one service's settings class
  here would create one for the other seven.

## [0.57.0] - 2026-08-03

### Removed
- **The Layer 2 DB-monitoring pipeline, in full.** `monitoring/persistence.py`
  (`PersistenceMiddleware`), `monitoring/redis_buffer.py`, `monitoring/models.py` (the
  `monitoring` schema's SQLAlchemy models) and the whole `monitoring/tasks/` package
  (`flush_monitoring_buffer`, `aggregate_hourly_metrics`, `aggregate_daily_metrics`,
  `create_next_day_partition`, `cleanup_old_monitoring_logs`).

  It never ran. Every entry point was gated on `MONITORING_DB_URL`, which was set in no
  `.env` and no `.env.example` anywhere in the workspace — so `enable_persistence` was
  always False and the five Celery tasks logged "skipping, not configured" on every tick,
  hourly, in four services. Prometheus + Grafana already covered the same ground; this was
  a second, unpopulated stack.

  **Breaking, but inertly so:** `setup_monitoring()` drops the `enable_persistence` and
  `redis_url` parameters, and its startup log line drops the `"persistence"` key. Every
  fleet caller passed `enable_persistence=bool(settings.MONITORING_DB_URL)` — i.e. `False` —
  and none reads the return value. All four callers were updated in the same change.
- `BaseServiceSettings.MONITORING_DB_URL` and `.MONITORING_ENABLED`. The first had one
  reader per service (the beat-schedule gate, now gone); the second had **zero readers
  fleet-wide** and was still being set to `"true"` in `docker-compose.dev.local.yml`.
- `monitoring/prometheus_client.py` (`PrometheusClient`). Not part of the Layer 2 stack —
  it queried live Prometheus over HTTP — but its sole consumer was crm-core's
  `system-monitoring` admin endpoint, deleted the same day. Zero importers remain.
  `prometheus_endpoint.py` (the `/metrics` mount) is untouched and unrelated.

`MetricsMiddleware`, the provider factory and adapters, `normalize_path`, `instruments`,
tracing, Loki, and the db/celery instrumentation are all unchanged.

## [0.56.0] - 2026-08-02

### Added
- `BaseAPIException` accepts `headers`, forwarded to `HTTPException`. Two subclasses already
  hand-rolled this — `RateLimitError` assigned `self.headers` after `super().__init__`, and
  content-platform's `CMSBaseException` did the same — because the base would not take it.
  Both now go through the base. `AuthenticationError` forwards `headers` so a 401 can carry
  the `WWW-Authenticate` challenge RFC 9110 §11.6.1 requires.

  This unblocked shared-auth-lib's authorization convergence: `auth_dependencies.py` is the
  fleet's only producer of `WWW-Authenticate`, and converting its raw `HTTPException` to the
  typed exception would have dropped the header silently — nothing asserted it there.

### Fixed
- `tr_shared.middleware` no longer imports `APIIdempotencyMiddleware` eagerly. It is the only
  member requiring the `redis` extra, so `from tr_shared.middleware import
  register_exception_handlers` raised `ModuleNotFoundError: redis` for any consumer without
  it — shared-auth-lib pins `[http,logging]` and so could not reach the error handlers every
  service is required to install. Now a lazy `__getattr__` export, matching
  `tr_shared.monitoring`'s db/celery instrumentation. Importing the name still works.
- Webhook endpoint errors emit the canonical envelope. Four responses answered with
  `{"error": "<string>"}` — `error` must always be an object — and carried no correlation id:
  rate-limited (`WEBHOOK_RATE_LIMIT_001`), invalid signature (`WEBHOOK_AUTH_001`), invalid
  JSON (`WEBHOOK_VALIDATION_001`) and failed Meta handshake (`WEBHOOK_AUTH_002`).

## [0.55.0] - 2026-08-01

### Added
- `tr_shared.config.log_unclaimed_env_keys(env_file=".env") -> list[str]` and
  `tr_shared.config.unclaimed_env_keys(env_file, classes=None) -> list[str]` — name the env
  keys no settings class declares. Every service's Settings is `extra="ignore"`, so a renamed
  or typo'd key is discarded silently; this is how a dev environment ended up pointed at
  production PropertyFinder. The collector unions every reachable `BaseSettings` subclass with
  `env_prefix` applied, excluding classes defined in test modules (see Fixed below), so
  `AUTH_LIB_*` and module-level settings are not reported as orphans.
- `tr_shared.testing.assert_no_orphan_env_keys(repo_root, *, extra_classes=())` — asserts
  every `.env.example` key has an owner: a settings field, or a name referenced in a compose
  file, Dockerfile, shell script or non-Python source. Runs on the committed template, not the
  gitignored `.env`, so it gates in CI rather than failing per-machine. Registered as **G15**
  in `docs/shared/TR_Testing_Standard.md` §10 (corrected post-release: originally logged here
  as G13, which was already taken by the shell environment-vocabulary guard).

### Fixed
- Error responses now surface `exc.headers`. `Retry-After` on a 429 and `WWW-Authenticate` on a
  401 were built by the raising code and then dropped by the handler. Transport-controlled
  headers (`content-length`, `content-type`, `transfer-encoding`, `connection`) are filtered
  out — a forged `Content-Length` is a request-smuggling primitive, not a header to pass on.
- Settings classes defined in test modules are excluded from owner auto-discovery. A fixture
  class that declared a key marked a genuinely-orphaned key as claimed — a false negative in
  the guard. Explicit `classes=` / `extra_classes=` are unaffected.
- The `.env.example` exemption scans `*.go` as well as compose/Dockerfile/shell. WAM's Go bot
  reads `WHATSMEOW_DB_PATH` and `CREWAI_BASE_URL` via `os.Getenv`; both were reported as
  orphans the guard told developers to delete.
- That same scan now skips `.worktrees` alongside `.venv`, `.git` and `node_modules`, matching
  `guards.iter_shell_files`. A worktree holds a copy of the repo at another revision, so a key
  consumed only on another branch could look claimed on this one.

### Changed
- **Breaking (no known consumers):** `reachable_settings_classes()` → `config_owner_classes()`,
  and `assert_env_example_is_declared()` → `assert_no_orphan_env_keys()`. Both were added in
  the unreleased range above and are renamed before first release: the first no longer returns
  everything reachable, and the second now matches the `assert_no_*` family used by every other
  guard in the testing standard's §10.

## [0.54.0] - 2026-08-01

### Added
- `tr_shared.phone.to_e164(value, default_region="AE") -> str | None` — normalizes a raw
  phone string to E.164 for a valid, plausibly-WhatsApp-reachable number, `None`
  otherwise. Never raises: unparseable, invalid, or non-mobile-reachable input (including
  landlines) all return `None`. Behind a new opt-in `phone` extra (`phonenumbers>=8.13.0`)
  so services that never touch phone data don't pull the dependency.

### Why
Owner-phone ingestion (DLD) needs one SSOT for turning free-text phone strings into a
dialable, WhatsApp-reachable format instead of each service re-implementing ad hoc
parsing. `to_e164` deliberately returns `None` for valid-but-non-mobile numbers such as
landlines — mobile-reachability is the intended semantics, not general E.164 conversion,
so a valid landline is treated the same as an invalid number by design.

### Migration
None. New opt-in extra — add `tr-shared-lib[phone]` (or the `phone` extra alongside your
existing extras) to pull in `phonenumbers`; services that don't need phone normalization
are unaffected.

## [0.53.0] - 2026-07-31

### Added
- **G14** — the pytest plugin now refuses to run when the interpreter belongs to a
  different service's `.venv` than the repo under test. Checked in
  `pytest_load_initial_conftests`, before any collection, and skipped entirely when the
  repo has no `.venv` (Docker images and CI install into the system environment).

### Why
Eight services sit side by side in this monorepo, each with its own `.venv`. Activate one
— or let an editor activate it — and `VIRTUAL_ENV` plus a `PATH` entry follow you into
every other service. `uv run pytest` there resolves the `pytest` executable out of the
*activated* venv, and the whole session imports from its `site-packages`.

Nothing announces this. It surfaces only where the two dependency sets happen to differ,
and then it lies: tr-people-finance reported **74 collection errors** for a missing
`email_validator` that was installed in its own venv the entire time, because the run was
using tr-media-service's, which does not depend on it. The only clue is the other
service's path inside the traceback, which is easy to read straight past — the obvious
reading is "a dependency is missing", and that sends you to fix something that was never
broken.

The guard belongs in the plugin rather than in eight `conftest.py` copies: every service
already loads it through the `pytest11` entry point, so there is no adoption gap and no
per-service list to keep current. Both paths are `resolve()`d before comparison, so a
symlinked checkout is not a false positive.

### Migration
None. A correctly-configured run never notices it. A run that trips it was already
broken — it now says so in one line naming both paths, instead of failing later as an
`ImportError` for a package that is present.

## [0.52.0] - 2026-07-31

### Fixed
- `tr_shared.testing.lanes.run_needs_infrastructure` no longer consults `markexpr`
  before the paths. `pytest tests/unit/ -m integration` used to short-circuit to
  `True` and provision a Postgres + Redis pair for a run that can select nothing:
  the lane marker is *derived from the path*
  (`plugin.pytest_collection_modifyitems`), so no test under a unit path ever
  carries the integration marker.

### Changed
- Adopted ruff as the lint + format gate (config, dev dependency, CI job,
  pre-commit hooks) and applied `ruff check --fix` + `ruff format` across the
  tree. `.git-blame-ignore-revs` records the reformat commit so `git blame` skips
  it. No behavioural change — style only, but it is why this release touches 148
  files.
- Rewrote 9 tests left behind by earlier source rewrites (`#7`). They asserted
  against signatures that no longer existed and had been passing vacuously.

### Why
The lane bug cost this library's own unit lane roughly 90 seconds per run, and
failed outright whenever the Docker daemon was busy — the shape every service in
the fleet then inherits. It is the third instance of one root cause: the lane is
decided from `argv` *before* anything is collected, so every wrong answer is a
guess made too early. Paths now outrank the marker expression.

`markexpr` stays in the signature deliberately. The plugin passes it, and keeping
it makes the regression explicit in the tests rather than something a future
refactor can quietly reintroduce.

### Migration
None. A bare `pytest -m integration` still provisions — not because of the marker,
but because it names no paths, which is unchanged behaviour. Services get this on
their next pin bump; no code change is required of them.

## [0.51.0] - 2026-07-31

### Added
- `HttpHeader.ORIGINAL_IP` (`X-Original-IP`) — the originating client's IP as
  observed by the gateway at the socket. The gateway strips any inbound copy
  before re-deriving it, so downstream reads a gateway-asserted value rather than
  a caller-supplied one.

### Removed
- **Breaking:** `register_integration_cache_handlers` is no longer exported from
  `tr_shared.integrations`, and the event-driven cache-invalidation path it wired
  up is gone. `IntegrationConfigClient` now caches behind a plain TTL.

### Why
`ORIGINAL_IP` is deliberately **not** a `shared_auth_lib.SignedHeader` member.
Adding one there changes the canonical string of every signed request, which forces
a lockstep redeploy of the entire fleet — a gateway on one version and a service on
another produce different signatures and every route 403s. Because it is unsigned,
downstream must use it only for bucketing (rate limits), never for authorization.

The invalidation handlers were removed rather than fixed because the event path
duplicated what the TTL already guarantees, and a second invalidation mechanism is
a second thing that can silently stop working.

### Migration
No consumer in the fleet imported `register_integration_cache_handlers` — verified
across all eight services and shared-auth-lib before this entry was written — so
the removal is a no-op in practice. Anything outside the fleet that did import it
should delete the call: the TTL cache needs no registration.

## [0.50.0] - 2026-07-30

### Changed
- `tr_shared.contracts.s2s.wam_leads.BASE_PATH` moved from `/api/v1/leads` to
  `/api/v1/internal/leads`.

### Added
- A worked "adding a provider" guide on `monitoring.factory`, documenting the five
  steps and the two things they hide: a provider needing its own configuration
  still requires new kwargs on both `create_*_provider` and `setup_monitoring`, and
  the `provider` arguments are typed `str` rather than the enums, so a typo raises
  from the factory's terminal `ValueError` instead of failing at the call site.

### Why
The `/internal` prefix is load-bearing, not cosmetic. tr-whatsApp-marketing-agent
mounts `GatewayHMACMiddleware` app-wide, which 403s any unsigned request outside its
skip list, and `/api/v1/internal/` is that skip list's only business-route entry.
The contract has to name the path the provider actually serves, or tr-lead-management's
`WAMClient` signs nothing and gets a 403 that looks like an auth bug.

### Migration
Consumers reading `BASE_PATH` from the contract need no change — that is the point
of the contract. Anything that hardcoded `/api/v1/leads` for WAM must be repointed.

## [0.49.3] - 2026-07-30

### Added
- `tr_shared.testing.guards.assert_environment_vocabulary` (G13) — fails a
  service whose shell scripts compare `$ENVIRONMENT` against anything outside
  the canonical four (`development`, `test`, `staging`, `production`).
- `tr_shared.testing.guards.iter_shell_files`, plus an `iterator=` parameter on
  `find_violations`, so a guard can walk `.sh` files through the same
  `Exemption`/staleness machinery the Python guards already use.

### Fixed
- `TEST_DATABASE_URL` (the documented no-Docker escape hatch) never ran the
  service's `migrate_command`. The branch returned before `provision()`, so the
  database stayed empty and the run failed with `relation "..." does not exist`.
- The same branch pointed cache, Celery broker and Celery result backend at a
  single `TEST_REDIS_URL`, collapsing the three-index isolation the container
  path deliberately provides.

### Why
The environment-vocabulary guard this replaces lived in one service and matched
`ENVIRONMENT==`/`!=` adjacently. Shell writes `[ "$ENVIRONMENT" = "dev" ]` — a
quote and a space intervene — so it scored **zero hits on four scripts holding
five real violations**. It also enumerated the wrong spellings (`dev|local|prod
|stage`) rather than the right ones, so `qa`, `uat` and `Production` passed. G13
inverts that: anything not in the canonical set is a violation.

The override branch is what crm-core's CI takes. It stayed red for five
consecutive runs while its workflow comment claimed schema construction was
handled elsewhere — the branch reported success by returning early, which is the
worst failure shape available. `run_migrations()` and `redis_triple()` are now
extracted and shared with `provision()`, because two copies of "how this service
migrates" is what let the two paths drift apart in the first place.

### Migration
G13 is opt-in — call `assert_environment_vocabulary(service_root)` from a
service's guard test. Two services currently fail it (`tr-crm-core`,
`tr-people-finance`); adopt after fixing their scripts, not before.

Services already setting `TEST_DATABASE_URL` will now have migrations run
against that database on every session. This is the intended behavior change:
Alembic `upgrade head` is idempotent, so an already-migrated database is a
no-op.

## [0.49.2] - 2026-07-30

### Fixed
- `tr_shared.events.EventConsumer._process_message` now routes events with no
  registered handler to the dead-letter queue (when one is configured),
  instead of silently ACKing and discarding them with only a WARNING log.

### Why
Every consumer group on the shared `tr_event_bus` stream receives every event
type published by every module — a consumer registering a handler for one
event type still receives all the others. Discarding unknowns with no DLQ
trail meant a real production bug (missing handler registration, wrong event
type name, etc.) was invisible — the event was just gone. The malformed-
message and retries-exhausted paths already route to DLQ; the no-handler path
was the one gap. `tr-crm-core`'s notification module had already independently
patched around this exact gap with a `NotificationEventConsumer` subclass
override — this fix makes that override redundant (see `tr-crm-core`'s
`2026-07-30-event-consumer-dlq-routing.md` plan for its removal).

### Migration
None — drop-in fix, no signature change. Bump the pin and redeploy. Consumers
that previously relied on unknown events vanishing silently will now see them
in `{stream_name}_dead_letter` — this is the intended behavior change.

## [0.48.1] - 2026-07-29

### Fixed
- `tr_shared.events.create_outbox_drainer_task` now runs its drain task via
  `run_async_in_celery` instead of a raw `asyncio.run()` per tick.

### Why
`asyncio.run()` opens and closes a fresh event loop on every tick. Services
that also adopted `run_async_in_celery` (one persistent loop per worker
process) for their other Celery tasks got `RuntimeError: ... attached to a
different loop` on the outbox-drainer task specifically, because the two
loop-management strategies fought over the same async DB engine/redis
connections inside the same forked worker process.

### Migration
None — drop-in fix, no signature change. Bump the pin and redeploy.

## [0.48.0] - 2026-07-29

### Changed (BREAKING)
- `BaseServiceSettings.ENVIRONMENT` is now typed `Environment`, not `str`.
  Non-canonical values (`dev`, `local`, `prod`, `stage`, `Production`) raise at
  startup instead of being silently accepted.

### Why
`ENVIRONMENT=prod` previously booted a service with every production guard
skipped — empty `DATABASE_URL`, wildcard CORS, blank `SERVICE_TOKEN` and
localhost Redis all accepted, because the validator matched the exact string
`"production"`.

### Migration
Set `ENVIRONMENT` to one of `development`, `test`, `staging`, `production`.
Replace any local dev-environment set with `settings.is_local`.

## [0.47.0] - 2026-07-28

### Added
- `tr_shared.testing.transaction_guard` — G6d: catches `.delay()`/`.apply_async()`
  dispatched while the caller's tracked SQLAlchemy session still has an open,
  uncommitted transaction, under Celery eager mode. `install_transaction_guard(app)`
  connects to `task_prerun` (the signal Celery's tracer fires for both eager and
  real execution — `before_task_publish` does NOT fire in eager mode, since
  `apply_async()` short-circuits straight to `apply()`); `track_session(session)`
  opts a session in around the dispatch to check.
- `tr_shared.testing.stubs` — shared test fakes for the two third-party
  integrations with real cross-service duplication (PropertyFinder, Bayut — each
  independently hand-mocked in crm-core, content-platform, and lead-management
  today, with three different mocking mechanics). `MockTransportBuilder`
  (`stubs/http_stub.py`) drives the real `httpx.AsyncClient`/`Client` via
  `httpx.MockTransport`, not patched internals. `PropertyFinderStub`/`BayutStub`
  wrap it with the endpoints the fleet's clients call, plus
  `sign_propertyfinder_webhook`/`sign_bayut_webhook`, which sign fake webhook
  payloads with the same production verifiers (`tr_shared.webhooks.providers.*`)
  real deliveries are checked against.

### Notes
- Supabase, Gemini, HikCentral, and SuprSend were investigated for the same
  treatment and explicitly NOT built: each is either single-service or has no
  existing stub at all — no real duplication to remove, so a shared fake would be
  a speculative abstraction with nothing to deduplicate.

## [0.45.0] - 2026-07-28

### Added
- `tr_shared.testing` — reusable structural guards for service test suites.
  `tenant_header_guard` exposes an AST scanner (`find_raw_tenant_header_readers`,
  `scan_source_for_raw_tenant_header_reads`) plus assertion helpers
  (`assert_no_undocumented_raw_tenant_header_reads`, `assert_no_stale_exemptions`,
  `assert_exemptions_are_machine_verified`) and an `Exemption` dataclass.

### Notes
- The invariant guarded is fleet-wide — the raw `X-Tenant-ID` header is identity
  CONTEXT, never an authorization input — but the code that can break it lives in
  eight repositories. A private per-service copy guarded one eighth of the risk:
  running the shared version across the fleet immediately surfaced an unguarded
  reader in tr-api-gateway and one in tr-lead-management.
- An `Exemption` must carry a machine-checkable claim (`requires_symbols`, or
  `must_be_inert`), not prose alone. A prose reason stays true-looking long after
  the gate it describes is deleted.
- The matcher handles the forms real code uses, not just literals: normalised keys
  (`HttpHeader.TENANT_ID.value.lower()`), a headers mapping arriving as a function
  parameter, `dict(request.headers)` wrappers, module-level key constants,
  subscript access, `Header(alias=...)` params, and sources carrying a UTF-8 BOM.
  Outbound client headers are deliberately not flagged.
- Additive only. No existing module changed; nothing to migrate.

## [0.44.0] - 2026-07-27

### Added
- `tr_shared.contracts.Environment` — the canonical deployment-environment
  vocabulary (`development`, `test`, `staging`, `production`) with an `is_local`
  property. Single source of truth for every service and library.
- `BaseServiceSettings.is_production`, `.is_development`, `.is_local`.

### Changed
- `BaseServiceSettings.validate_production_config` now branches on
  `self.is_production` instead of comparing `ENVIRONMENT` to a string literal.

### Notes
- Additive and non-breaking. `ENVIRONMENT` is still typed `str`; the strict
  retype ships in 0.45.0 once every deployed value is canonical.

## [0.43.0] - 2026-07-27

### Changed
- `db.BaseRepository` now raises `ValueError` when `tenant_id` is `None` on
  `get_by_id`, `get_all`, `find_by_field`, `find_by_field_in`, `get_paginated`,
  `count` and `soft_delete`. Previously such a call rendered
  `tenant_id IS NULL` against a NOT NULL column — failing closed, but silently,
  so a caller that lost its tenant saw an empty result set instead of an error.
  Matches the existing guard on `create()`.

## [0.40.1] - 2026-07-24

### Added
- `tr_shared.logging.safe_log_context`, `sanitize_traceback`, `sanitize_for_logging`,
  `sanitize_context` — promoted from tr-crm-core's notification module. The shared
  structlog processor (`_mask_sensitive_fields`) only redacts by key name, missing
  raw exception text and `exc_info=True` tracebacks (SQL bound parameters, device
  tokens, emails). `safe_log_context(error)` sanitizes both `str(error)` and the
  formatted traceback for use in `extra={**ctx, **safe_log_context(e)}` logging
  calls, available to every service now instead of just tr-crm-core.

## [0.40.0] - 2026-07-24

### Added
- `contracts.s2s.listing_internal.PortalSyncStatus` — SSOT for
  `listing_schema.listing_portal_publications.portal_sync_status`
  (`pending`/`syncing`/`synced`/`error`/`disabled`/`action_required`), the
  CHECK-constrained vocabulary owned by tr-content-platform. tr-crm-core
  previously declared its own disagreeing copy (`RecentSyncStatus` =
  `success`/`failed`/`pending`), which made `status_filter=success|failed`
  match zero rows and made every sync-activity description fall through to the
  `"Sync pending"` fallback. Both become structurally impossible once both
  sides import this.
- `contracts.s2s.listing_internal.recent_sync_activity()` path builder plus
  `PortalSyncActivityRow` / `PortalSyncActivityPage` response models — the S2S
  contract that replaces tr-crm-core's cross-schema raw SQL read of
  `public.listing_portal_publications`.
- `contracts.s2s.listing_internal.PORTAL_PUBLICATIONS_BASE_PATH` — second
  resource prefix under the same provider root.
- CI now runs `tests/contracts` (it previously ran only the event-bus suites, so
  no S2S contract test was gated).
- `contracts.s2s.listing_internal.PortalSyncActivityQuery` — the query vocabulary
  for that endpoint (`portal_name`, `sync_status`, `limit`, `hours_back`) with
  `extra="forbid"`, so a drifted parameter name is a 422 rather than an HTTP 200
  with the filter silently ignored. This is also what lets tr-crm-core delete
  `RecentSyncStatus` outright — it otherwise survives solely to validate
  `status_filter`.

### Removed
- `contracts.s2s.listing_internal.BASE_PATH` removed and replaced by
  `INTERNAL_ROOT` + `LISTINGS_BASE_PATH` + `PORTAL_PUBLICATIONS_BASE_PATH`. A
  bare `BASE_PATH` became ambiguous once the module carried two resources. No
  caller imported the old name (verified across tr-crm-core,
  tr-content-platform, tr-lead-management); every emitted path is
  byte-identical, pinned by `test_existing_listing_paths_unchanged_after_prefix_split`.

## [0.33.0] - 2026-07-15

### Added
- **PEP 561: `py.typed` marker.** `tr_shared` now ships as a typed package, so
  downstream services' type checkers see its real annotations instead of treating
  every symbol as `Any`. Notably `BaseRepository.db_session` is now seen as
  `AsyncSession`, so `.execute(...).scalar_one_or_none()` etc. carry real types.

### Changed
- `db.base` mixins (`TimestampMixin`, `TenantMixin`, `AuditMixin`,
  `SoftDeleteMixin`) and `BaseModel.id` converted from bare `Column` to
  SQLAlchemy 2.0 `Mapped[...]` / `mapped_column(...)`. Type-only, runtime
  byte-identical — every model inheriting `BaseModel` now has correctly typed
  `id`/`tenant_id`/`created_at`/`updated_at`/`created_by`/`updated_by`/
  `deleted_at`/`is_active` for consumers' type checkers.

### Fixed
- `__version__` realigned to `[project].version` (had drifted to 0.32.1).

## [0.32.2] - 2026-07-15

### Changed
- `events.payloads.admin.AdminLeadScoringDeletedV1.deleted_count`: tightened from
  `int | str` to `int`. The `"all"` string sentinel on delete-all is gone — the
  emitter (tr-crm-core lead-scoring) now reports the real deactivated row count as
  an int. No consumer read the string form.

## [0.32.1] - 2026-07-02

### Fixed
- `middleware.register_exception_handlers`: `validation_exception_handler` now
  wraps `exc.errors()` in `fastapi.encoders.jsonable_encoder`. A Pydantic v2
  `field_validator` that raises `ValueError` leaves a live `ValueError` object in
  `ctx.error`, which is not JSON-serializable — the raw `exc.errors()` crashed
  `JSONResponse` serialization, so `GlobalErrorHandlerMiddleware` turned it into a
  **500 instead of the intended 422**. Any downstream service with a raising
  field-validator was affected (e.g. tr-whatsApp-marketing-agent phone validation).

## [0.25.0] - 2026-06-13

### Added
- `tr_shared.db.run_async_migrations(url, do_run_migrations, *, connect_args=None)`
  — canonical async-engine runner for Alembic `env.py` online mode. Builds a
  NullPool asyncpg engine in Supavisor session mode (6543→5432) and drives
  `do_run_migrations` via `connection.run_sync`. Consolidates the
  `create_async_engine` + `run_sync` boilerplate each async-migration service
  hand-rolled. Part of standardising the platform on a single asyncpg driver
  for both runtime and migrations (no psycopg2/psycopg3).

### Deprecated
- `to_sync_url` / `to_migration_url` — they force the sync psycopg2 driver.
  Migrated services should use `run_async_migrations` + `to_session_mode_url`.
  Retained for services not yet converted.

## [0.24.0] - 2026-06-13

### Changed
- `CMSBlogEventV1.blog_slug` is now optional — blog lifecycle events (notably the
  bulk-operations path) don't all carry a slug, so requiring it was wrong. Page
  events still require `page_slug` (always present).

## [0.23.0] - 2026-06-13

### Changed
- `CMSPageEventV1` and `CMSBlogEventV1` gained required `entity_type` + `entity_id`
  fields — they are carried on the wire (the CMS publish task injects them) and
  read by the notification/activity consumers for entity linking. Brings the CMS
  payloads in line with the hr/finance/listing-audit/lead models. (Enables the
  content-platform CMS typed-payload adoption, W1-C2.)

## [0.22.0] - 2026-06-13

### Changed (BREAKING)
- `EventProducer.__init__` now **requires** `source_service` (keyword-only) and
  validates it against the `Feature` spine at construction. The old
  `source_service="unknown"` default is gone — a deployable name or any
  non-Feature value raises `ValueError`. This closes the permanence hole where
  the public constructor bypassed `make_event_producer`'s Feature guard. Bare
  `EventProducer()` now raises `TypeError`. All in-tree service emitters already
  pass valid Feature values; one WAM site constructing a bare producer must be
  fixed on adoption.

### Added
- Typed payload modules completing the P1-8 set:
  - `payloads/cms.py` — `CMSPageEventV1` (+ Updated/Published/ReviewRequested/
    Approved/Rejected subclasses), `CMSBlogEventV1` (+ Updated), and
    `CMSLandingPagePublishedV1` with nested `CMSLandingPageContextV1` /
    `CMSLandingPageMediaV1`. Canonical redesign: fixed `actor_id`/`recipient_id`
    replace the legacy dynamic `{action}_by` keys.
  - `payloads/lead.py` — `LeadCreatedV1` (unified superset of the two emit
    shapes), `LeadAssignedV1`, `LeadStatusChangedV1`, `LeadQualifiedV1`,
    `LeadFollowupDueV1`. PII fields carry hashed values only.
  - `payloads/wam.py` — `WAMLeadQualifiedV1` (+ nested `WAMQualificationResultV1`),
    `user_number` digits-only validator.
  - `payloads/listing.py` — `ListingAuditEventV1` (single model for the 13
    audit-path listing.* events; drops the redundant `event_type`-in-data key,
    retains `entity_type`).
  - `payloads/finance.py` — `FinanceInvoiceEventV1`,
    `FinanceCardTransactionImportedV1`, `FinanceCardTransactionMatchedV1`.
    (`finance.commission.paid` has no emitter and is intentionally unmodelled.)
  - `payloads/hr.py` — `HRApplicationSubmittedV1`, `HRApplicationStageChangedV1`
    (the latter reused for hired/rejected).

### Fixed
- `pyproject.toml` version synced to `__version__` (was 0.19.0 vs 0.21.0). A new
  parity test asserts the two never drift again.

## [0.21.0] - 2026-06-12

### Added
- `FinanceEvents.EXPENSE_APPROVAL_REMINDER` (`finance.expense.approval_reminder`) —
  emitted by people-finance's approval-reminder task (P5 C2 adoption).
- `EntityType.FINANCE_EXPENSE` (`finance.expense`) — for people-finance's approval
  entity-type adoption (P5 D1; replaces the local `ApprovalEntityType.EXPENSE`).

## [0.20.0] - 2026-06-12

### Added
- `tr_shared.events.payloads.listing`: typed payloads for the PropertyFinder-keyed
  listing lifecycle events (single-shape, domain-path only) — `ListingPfEventV1`
  (base), `ListingSaleV1` (sold/rented), `ListingExpiredV1`, `ListingRepublishedV1`,
  `ListingDeletedV1`. Consumed by tr-content-platform listing adoption (P4 C2 clean
  subset). The dual-shape status-change events + cms dynamic-key events are NOT
  modelled yet (need emitter canonicalisation).

## [0.19.0] - 2026-06-10

### Added
- `tr_shared.events.payloads`: typed `{Feature}{Event}V1` models for every event
  crm-core produces — `activity` (comment added/edited/deleted, log_created),
  `admin` (lead_source/assignment_rule/lead_scoring/nurture_campaign/module +
  `IntegrationPlatformEventV1` moved here from crm-core, now str ids),
  `notification` (sent, lead_reassign/overdue_requested), `auth`
  (admin.user.created/updated, admin.role.assigned), `lms` (quiz
  generated/assigned/expired). All `EventPayload` (`extra="forbid"`), fields
  field-exact to today's emitted dicts. Publish-side of D-PAYLOAD (P3-S2-4).

### Changed
- `IntegrationPlatformEventV1`: `platform_id`/`tenant_id` `UUID`→`str` and base
  `BaseModel`→`EventPayload` (callers stringify ids at emit; wire bytes unchanged).

## [0.18.0] - 2026-06-10

### Added
- `FinanceEvents`: 11 expense/invoice/card_transaction members (`EXPENSE_CREATED`,
  `EXPENSE_SUBMITTED`, `EXPENSE_APPROVED`, `EXPENSE_REJECTED`, `EXPENSE_PAID`,
  `EXPENSE_REIMBURSED`, `INVOICE_CREATED`, `INVOICE_SENT`, `INVOICE_PAYMENT_RECORDED`,
  `CARD_TRANSACTION_IMPORTED`, `CARD_TRANSACTION_MATCHED`).
- `DealEvents.AMOUNT_CHANGED`; `HREvents.OFFER_SENT` / `OFFER_ACCEPTED`.
- Completes the registries the notification + activity-logger consumers match on
  (P3-S2-3) — closes the last bare-string consume gaps in crm-core.

## [0.17.0] - 2026-06-10

### Added
- `NotificationEvents.SENT = "notification.sent"` — registry member for the
  notification-emitted `notification.sent` event (closes the last bare-string gap
  blocking crm-core's event-registry adoption, P3-S2).

## [0.16.0] - 2026-06-08

### Added
- `tr_shared.events.payloads`: strict `EventPayload` base (`extra="forbid"`) and
  the `task` feature's typed payload models (pilot).
- `tr_shared.events.helpers`: `publish_event` (one standard typed publish path),
  `parse_payload` (one standard typed consume path), and `make_event_producer`
  (constructs a producer whose `source` is a `Feature` — invariant guard).

Additive. Other features' payloads are added with each service's adoption.

## [0.15.0] - 2026-06-08

### Added
- `tr_shared.contracts` package: `Feature` taxonomy spine (17), `EntityType`
  flat StrEnum with `.feature()`, `Priority`/`Channel` enums, and a structured
  `GLOSSARY` with a drift-guard test.
- Event registries: `TaskEvents`, `NotificationEvents`, `WAMEvents`.
- `CMSEvents`: page-review events (`PAGE_UNPUBLISHED`, `PAGE_REVIEW_REQUESTED`,
  `PAGE_APPROVED`, `PAGE_REJECTED`).

Purely additive — no existing symbols changed. Service adoption + data
migrations land in later phases.

## [0.12.0] - 2026-04-21

### Added — Phase 0 foundations for tr-be-admin-panel PR #87 permanent fixes

#### `tr_shared.db.migrations` (NEW sub-package)
- `concurrent_index_context(op)` — context manager wrapping Alembic's `autocommit_block()` for safe `CREATE INDEX CONCURRENTLY` on populated tables.
- `add_check_constraint_deferred(op, *, table, schema, constraint_name, predicate)` — adds CHECK via `NOT VALID` + `VALIDATE CONSTRAINT` pattern.
- `add_fk_deferred(op, ...)` — same deferred pattern for FKs; **refuses cross-schema references** with `CrossSchemaFKError` per TR service-isolation rules.

  > **All six `tr_shared.db.migrations` DDL helpers listed in this 0.12.0 block were removed in Unreleased** — `concurrent_index_context`, `add_check_constraint_deferred`, `add_fk_deferred`, `CrossSchemaFKError`, `dedup_with_table_lock` and `UNDELIVERED_EVENTS_COLUMNS`. See the Removed entry at the top of this file.
- `dedup_with_table_lock(op, *, table, schema, partition_by, order_by, ...)` — LOCK TABLE SHARE ROW EXCLUSIVE + CTE dedup. Prevents concurrent-write race windows during migration dedup.
- `bootstrap_schema_and_version_table(connection, *, schema, version_table)` — one-shot `CREATE SCHEMA` + optional version-table relocation from legacy schema. Replaces fragile double-commit patterns in service `env.py` files.
- `make_service_include_object(target_schema, target_metadata)` — Alembic `include_object` filter covering tables, indexes, constraints, FKs, sequences. Previous per-service implementations only filtered tables.
- `UNDELIVERED_EVENTS_COLUMNS` SQL constant for per-service outbox table migrations.

#### `tr_shared.exceptions`
- `BaseAPIException` contract freeze: any subclass skipping `super().__init__(...)` now raises `TypeError` at construction time instead of producing a broken response at render time. Enforced via `__init_subclass__` wrapper.
- Module-level `__all__` frozen.

#### `tr_shared.integrations`
- `GEMINI_PLATFORM_NAME = "Google Gemini AI"` — canonical string.
- `KNOWN_PLATFORM_NAMES` extended with `GEMINI_PLATFORM_NAME` — admin-panel CHECK constraint generated from this frozenset prevents drift.
- `PUBLIC_CONFIG_KEYS` — **allowlist** of non-sensitive platform config keys. Replaces blocklist-based secret redaction across services.
- `sanitize_public_config(config)` — helper that drops any key not on the allowlist.

#### `tr_shared.events`
- `DurableEventPublisher` — transactional-outbox publisher. Writes to `{schema}.undelivered_events` via caller's `AsyncSession`, joining caller's transaction. Raises `RuntimeError` when called outside a transaction.
- `drain_outbox(session_factory, producer, schema, ...)` — drainer that publishes pending rows to Redis Stream, applies `RetryPolicy` with exponential backoff, dead-letters after `max_retries`, fires `on_dead_letter` callback. Events are never silently lost.
- `create_outbox_drainer_task(celery_app, ...)` — Celery task factory pairing with `drain_outbox`.
- `DEFAULT_DRAINER_INTERVAL_SECONDS = 30` — recommended beat interval; services override per their own load profile.

#### `tr_shared.http`
- `InternalServiceClient` — typed wrapper around `ServiceHTTPClient` for `/api/v1/internal/*` consumers. Parses `SuccessResponse` envelope, injects `X-Tenant-ID` header, translates HTTP status + error body into `tr_shared.exceptions.*` (400→`ValidationError`, 401→`AuthenticationError`, 403→`AuthorizationError`, 404→`NotFoundError`, 409→`ConflictError`, 429→`RateLimitError`, 5xx/timeout→`ServiceUnavailableError`/`ServiceTimeoutError`).

### Notes
- No breaking changes to existing exports. New `BaseAPIException` subclass contract is stricter but all in-library subclasses already comply; external subclasses should be audited before upgrading.
- `EventProducer` (at-most-once) is **not** deprecated; `DurableEventPublisher` is the new path for reliable delivery.
- Sibling service `alembic/env.py` files should migrate to `bootstrap_schema_and_version_table` + `make_service_include_object` in Phase 3 of the parent plan.

## [0.6.0] - 2026-03-01

### Added
- Monitoring module: `setup_monitoring()` single-call setup for Prometheus + Loki + Tempo
- MetricsMiddleware for automatic HTTP request metrics (counters, histograms, active requests)
- PersistenceMiddleware (Layer 2) for Redis-buffered request logging to central DB
- Provider abstraction: MonitoringProviderFactory with Prometheus, Loki, OTLP, and Noop adapters
- LokiHandler for structured log shipping to Grafana Loki
- Distributed tracing setup via OpenTelemetry OTLP/gRPC exporter
- Prometheus endpoint: standalone HTTP server or FastAPI route strategies
- Rate limiter module: sliding window and fixed window algorithms
- RateLimitMiddleware and `rate_limit()` FastAPI dependency
- MemoryFallback for rate limiting when Redis is unavailable
- Events module: EventProducer and EventConsumer via Redis Streams
- EventEnvelope canonical format, dead-letter queue, retry policies
- InMemoryIdempotencyChecker for deduplication

## [0.5.0]

### Added
- Cache module: CacheService with provider-agnostic JSON serialization
- CacheProviderFactory with Standard Redis and Upstash adapters
- CacheInterface abstract base and CacheResult (hit/miss/error distinction)
- HTTP module: ServiceHTTPClient with exponential backoff retry
- CircuitBreaker state machine (CLOSED -> OPEN -> HALF_OPEN)
- Celery module: `create_celery_app()` factory with pre-configured defaults

## [0.4.0]

### Added
- Database module: BaseModel with TimestampMixin, TenantMixin, AuditMixin, SoftDeleteMixin
- BaseRepository with mandatory tenant_id scoping on all queries
- Async engine and session factories (PgBouncer-safe NullPool)
- Middleware module: CorrelationIDMiddleware, GlobalErrorHandlerMiddleware, LoggingMiddleware
- Config module: BaseServiceSettings base class for all services
- Logging module: `configure_logging()` with JSON output (production) and text (development)
- Redis module: async client singleton with connection pooling
