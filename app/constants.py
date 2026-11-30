"""常量定义。"""

from __future__ import annotations

# 本地确定性字符 n-gram 哈希嵌入的维度，不依赖任何外部模型服务。
EMBEDDING_DIM = 32

# 空间可见性取值。
VISIBILITY_MEMBER = "member"
VISIBILITY_INTERNAL = "internal"

# 空间类型取值。
SPACE_TYPE_FAQ = "faq"
SPACE_TYPE_SPACE = "space"
SPACE_TYPE_SERVICE = "service"

# 复核队列条目状态。
REVIEW_STATUS_PENDING = "pending"

# 检索返回的片段上限。
DEFAULT_TOP_K = 3
