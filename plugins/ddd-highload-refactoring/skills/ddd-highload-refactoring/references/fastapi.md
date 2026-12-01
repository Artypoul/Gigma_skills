# FastAPI/Python high-load implementation

## Discover actual versions and runtime
Read lockfile, Python version, FastAPI/Starlette/Pydantic/SQLAlchemy drivers, ASGI server configuration, process/worker model, reverse proxy, container CPU/memory, timeout and pool settings. Resolve deployed versions if possible; do not extrapolate features from latest docs. Apply ddd-api-standard for HTTP/DB semantics.

## Suggested layout (adapt to repo, not mandatory)
    contexts/orders/domain/
    contexts/orders/application/
    contexts/orders/infrastructure/
    contexts/orders/api/
    bootstrap/
Domain objects remain independent of FastAPI, Pydantic transport DTOs, ORM sessions and external clients. Routers handle HTTP mapping, dependency resolution, auth scope and response/error conversion; use cases orchestrate business transitions and unit of work. Infrastructure handles persistence and integration. Do not return ORM lazy relationships that trigger I/O during serialization; map explicit DTOs in a valid session. Do not use global mutable request/session state.

## Async and process model
Trace all await/sync boundaries; blocking DB, network, file I/O or CPU work inside async routes blocks event loop. Choose async driver with bounded pools or execute bounded sync work in an appropriate executor; heavy CPU jobs use separate worker processes/services when justified. Bound threadpool usage and avoid unbounded create_task/gather; use structured concurrency, propagate deadlines and cancellation, supervise tasks and close resources in finally/context managers. Do not swallow cancellation or hide errors.
Lifespan creates and closes per-process shared pools/clients; request/job sessions are scoped, not shared across concurrent coroutines. Never hold DB transaction across network I/O or stream lifetime. Budget total connections across replicas, workers and background consumers. Verify server graceful shutdown and readiness behavior; do not use in-process background tasks for durable jobs.

## Streaming/SSE/WebSocket
Trace upstream stream, cancellation/disconnect, generator cleanup, socket write pressure, proxy timeouts and buffering, authentication refresh and reconnect policy. Bound per-connection buffers; slow consumer policy explicit (pause, coalesce, disconnect or durable cursor). No unbounded queue. Do not retry side effects after partial stream delivery unless idempotency and cursor contract are explicit. Preserve existing wire protocol, event types/order, sequence/resume semantics and terminal/error signals. Never assume a successful 200 means stream completion.
Measure concurrent connections, active generations, time to first event, inter-event gap, end-to-end latency, buffer occupancy, cancellation latency and retained resources after disconnect. Test slow clients, burst, upstream failure, client abort, reconnect and rolling restart.

## Validation
Preserve OpenAPI shape, auth, tenant scoping, errors/status, pagination, serialization and idempotency. Validate with actual integration tests and negative cases, not only mocked TestClient. Measure event-loop lag, pool wait, CPU, RSS, thread utilization, query count, and tail latency under realistic workload. Avoid worker count or pool-size tuning without measuring limits and overload behavior.
