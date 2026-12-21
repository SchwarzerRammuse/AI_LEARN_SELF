import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.ai.document.Document;
import org.springframework.ai.transformer.splitter.TokenTextSplitter;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

/**
 * 生成 RAG 评测用的切分结果 JSON，逻辑与 RagService.load() 保持一致：
 *   - 按文件名排序读取 knowledge/*.md（Spring 资源解析顺序与文件名顺序一致）
 *   - 使用 Spring AI TokenTextSplitter（CL100K tokenizer）
 *   - 全局递增编号：文件名-0、文件名-1……
 *
 * 用法（在仓库根目录执行，先让 Maven 生成依赖 classpath）：
 *   mvn -q -f projects/spring-ai-demo/pom.xml dependency:build-classpath -Dmdep.outputFile=target/classpath.txt
 *   java --class-path "$(Get-Content projects/spring-ai-demo/target/classpath.txt -Raw)" `
 *        labs/07-rag-eval/SplitChunks.java `
 *        projects/spring-ai-demo/src/main/resources/knowledge 200 30 `
 *        labs/07-rag-eval/chunks_200_30.json
 *
 * 参数：<knowledge 目录> <chunkSize> <chunkOverlap> <输出 json 路径>
 */
public class SplitChunks {
    public static void main(String[] args) throws Exception {
        if (args.length < 4) {
            System.err.println("用法: SplitChunks <knowledgeDir> <chunkSize> <chunkOverlap> <outputJson>");
            System.exit(1);
        }
        Path dir = Path.of(args[0]);
        int chunkSize = Integer.parseInt(args[1]);
        int chunkOverlap = Integer.parseInt(args[2]);
        Path outFile = Path.of(args[3]);

        TokenTextSplitter splitter = TokenTextSplitter.builder()
                .withChunkSize(chunkSize)
                .withChunkOverlap(chunkOverlap)
                .build();

        List<Path> files;
        try (Stream<Path> s = Files.list(dir)) {
            files = s.filter(p -> p.getFileName().toString().endsWith(".md"))
                    .sorted(Comparator.comparing(p -> p.getFileName().toString()))
                    .toList();
        }

        List<Map<String, Object>> out = new ArrayList<>();
        int idCounter = 0;
        for (Path f : files) {
            String source = f.getFileName().toString();
            String content = Files.readString(f, StandardCharsets.UTF_8);
            Document doc = new Document(content, Map.of("source", source));
            for (Document chunk : splitter.split(doc)) {
                Map<String, Object> row = new LinkedHashMap<>();
                row.put("id", source + "-" + (idCounter++));
                row.put("source", source);
                row.put("content", chunk.getText());
                out.add(row);
            }
        }

        String json = new ObjectMapper().writeValueAsString(out);
        if (outFile.getParent() != null) {
            Files.createDirectories(outFile.getParent());
        }
        Files.writeString(outFile, json, StandardCharsets.UTF_8);
        System.out.println("生成 " + out.size() + " 个切片 -> " + outFile);
    }
}