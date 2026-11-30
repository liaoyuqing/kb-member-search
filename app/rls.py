"""安全层：PostgreSQL 行级安全策略（纵深防御）。

应用层 SQL 已经在 WHERE 里排除内部空间；这里再用 RLS 做第二道数据库级保险：
即使应用被改坏或有人拿着会员视角的会话直连，数据库也只肯返回可见性匹配的行。

注意：业务连接通常以表属主身份运行，表属主默认绕过 RLS。
为了让策略真的生效，部署时按下面的步骤启用受约束的角色（见 README「行级安全」一节）：

1. ALTER TABLE kb_spaces ENABLE ROW LEVEL SECURITY;
2. 创建只读业务角色，授权 SELECT，并设置 FORCE ROW LEVEL SECURITY 让属主也受约束；
3. 在会话上下文写 set_config('kb.member_view', 'on', true)。

本模块只提供可复用的策略文本与上下文设置函数，迁移脚本负责在使用。
"""

from __future__ import annotations

from sqlalchemy import text

POLICY_NAME = "kb_spaces_member_policy"

POLICY_DDL = """
ALTER TABLE kb_spaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE kb_spaces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS {policy} ON kb_spaces;
CREATE POLICY {policy} ON kb_spaces
    USING (
        current_setting('kb.member_view', true) IS DISTINCT FROM 'on'
        OR visibility = 'member'
    );
""".format(policy=POLICY_NAME)


def set_member_view(session, enabled: bool) -> None:
    """在数据库会话上切换会员视角上下文。"""

    session.execute(
        text("SELECT set_config('kb.member_view', :v, false)"),
        {"v": "on" if enabled else "off"},
    )
