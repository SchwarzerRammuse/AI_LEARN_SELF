-- 阶段二深化 ① 对照实验：关键词检索 vs 向量检索
-- 同一个问题「RAG和微调有什么区别」：
--   * 向量检索（01-basic-vector-search.sql）按语义命中 rag.md-4，相似度 0.7484
--   * 关键词 ILIKE '%微调%' 只能命中字面包含「微调」的行；换种说法（字面不含「微调」）就查不到

-- 关键词 1：字面有「微调」
SELECT id, metadata->>'source' AS source, LEFT(content, 50) AS preview
FROM rag_documents
WHERE content ILIKE '%微调%';

-- 关键词 2：换个说法「改模型参数 / 调参数」——字面不匹配就会漏掉语义相关的片段
SELECT id, metadata->>'source' AS source, LEFT(content, 50) AS preview
FROM rag_documents
WHERE content ILIKE '%改模型%' OR content ILIKE '%调参数%';

-- 结论：关键词检索要求字面相同（同义词/换说法就失效）；
--       向量检索把语义相近变成向量距离近，不依赖字面。