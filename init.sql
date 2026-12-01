CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS chunks (
    id SERIAL PRIMARY KEY,
    documento TEXT,
    articulo TEXT,
    contenido TEXT,
    embedding vector(768),
    vigente BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS chunks_embedding_idx 
ON chunks USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);