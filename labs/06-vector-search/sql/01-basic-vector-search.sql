-- 阶段二深化 ①：手写向量检索 SQL（pgvector）
-- 用法：把 <VECTOR> 替换成 embed_query.py 打印出来的 1024 维向量字面量，例如
--   '[0.018812,-0.033600,0.005200,...]'
-- 或者直接运行：python labs/06-vector-search/embed_query.py "你的问题" --run

-- 1) 看表里有什么（7 个切片）
SELECT id, metadata->>'source' AS source, LEFT(content, 40) AS preview
FROM rag_documents
ORDER BY id;

-- 2) 向量检索 Top3：<=> 余弦距离（越小越相似）；相似度 = 1 - 余弦距离
SELECT id,
       metadata->>'source'                                      AS source,
       ROUND((1 - (embedding <=> '<VECTOR>'::vector))::numeric, 4) AS similarity
FROM rag_documents
ORDER BY embedding <=> '<VECTOR>'::vector
LIMIT 3;

-- 3) 看看「距离」本身长什么样（距离 = 1 - 相似度）
SELECT id,
       (embedding <=> '<VECTOR>'::vector) AS cosine_distance
FROM rag_documents
ORDER BY cosine_distance
LIMIT 3;

-- 4) 对照：不写 ORDER BY，只做普通 WHERE，看表和向量列的关系
SELECT id, pg_typeof(embedding) AS embedding_type, vector_dims(embedding) AS dims
FROM rag_documents
LIMIT 1;