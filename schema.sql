-- Run once on a dedicated StreamShelf PostgreSQL database using its owner role.
CREATE TABLE IF NOT EXISTS ss_sessions (
  token TEXT PRIMARY KEY CHECK (length(token)=64),
  expires_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS ss_sessions_expiry ON ss_sessions(expires_at);
CREATE TABLE IF NOT EXISTS ss_watchlist (
  token TEXT NOT NULL REFERENCES ss_sessions(token) ON DELETE CASCADE,
  title_id TEXT NOT NULL,
  PRIMARY KEY(token,title_id)
);
