# Storage adapters
Status: Designed (D-02, D-03); PostgreSQL relational path In V1

Apps ask for a **capability**, never a product. Each capability has adapters and one shared conformance test suite; an adapter is accepted only when it passes.

| Capability | Default | Alternatives | Used for |
|---|---|---|---|
| Transactional relational (ACID) | PostgreSQL | MySQL/MariaDB, SQLite (offline) | ledger, orders, permissions, metadata |
| Flexible documents | PostgreSQL JSONB | MongoDB, SQLite JSON | pages, post bodies, plugin settings |
| High-volume time series / logs | partitioned PostgreSQL | ScyllaDB/Cassandra, ClickHouse | messages, feed events, large audit volume |
| Cache / short-lived | in-process | Redis/Valkey | sessions, counters, rate limits |
| Search | PostgreSQL full text | Meilisearch, OpenSearch | products, pages, posts |
| Relationship graph | PostgreSQL tables | Neo4j | follows, friends, group membership |
| Files / media | local disk | S3-compatible | images, video, attachments |
| Event stream | database outbox | NATS, Kafka, RabbitMQ | real time, jobs, cross-app messages |

Honest limit: not everything can run on every database. The ledger and anything needing multi-row transactions accepts only a transactional relational adapter. Everything else is swappable.
