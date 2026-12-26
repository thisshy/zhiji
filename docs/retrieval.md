# 本地检索

在 `source` 目录运行以下命令。默认模型目录为 `../app/models/bge-small-zh-v1.5/`，可用 `--models` 改为其他模型根目录。只有第一条命令在文件缺失或校验失败时会访问 Hugging Face，第二条命令只做离线校验。

```powershell
..\app\python\python.exe -B scripts\fetch_model.py
..\app\python\python.exe -B scripts\fetch_model.py --check
..\app\python\python.exe -B tests\test_retrieval.py -v
```

模型来自 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)（MIT），使用 [Xenova 固定版本](https://huggingface.co/Xenova/bge-small-zh-v1.5/tree/75c43b069aac4d136ba6bc1122f995fedcfd2781) 的 `onnx/model_int8.onnx` 和 `tokenizer.json`，共约 24.3 MB。下载和加载时均校验文件大小与 SHA-256。

## 运行方式

- 检索只面向归属本人的已收录消息。搜索先检查标题和消息全文，再按需从本人发言的前缀索引补充相关内容。前缀取前 256 个字符，向量编码最多 96 个分词。助手回复支持全文和多词查找。纯数字和符号按字面搜索。
- 全局搜索为每个对话选一条代表结果，最多展示 14 个对话。精确匹配关闭语义和拆词补充。时间线仅查本人发言的原文，支持按月份筛选、正序和倒序，每次加载 25 条。对话内查找会返回所有命中消息的位置。
- 日历按本机日期统计本人对话中的提问和回复，不把某一天有对话当成当天已生成过洞察。每次点开原话都重新检查归属。
- 本机服务启动时在后台预热中文模型，预热期间可以直接查找原文。先提交关键词，再分批计算 512 维向量，每批最多 8 条，ONNX Runtime 使用 CPU 和两个计算线程。前台可在此期间查询。重复调用 `index` 跳过已完成且前缀未变的记录，并补齐中断时缺失的向量。
- 关键词检索优先完整短语，并参考中文相邻双字和英文单词。语义检索用 sqlite-vec 计算单位向量距离，折算成余弦相似度，默认保留 0.48 以上的候选。相似度只用于排序，不代表事实可信度。
- `status()` 的 `count` 表示可查前缀数，`vectors` 表示已保存的向量数，`ready` 表示模型和 sqlite-vec 均可用。缺依赖、模型损坏或扩展不可用时自动使用关键词。修复后重启程序并重新运行索引即可补算。
- `data/search.db`、同名 WAL 和共享内存文件属于个人数据。索引含明文前缀和向量，应与聊天数据一起保护，避免打包、提交或对外发送。调用 `prune` 可按有效 ID 清除过期前缀和向量。测试仅使用临时数据库及合成消息。
