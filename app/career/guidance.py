"""Read-only growth suggestions derived from the current JD and confirmed archive."""

from career_catalog import roles


TECH_PROJECTS = {
    'agent': ('做一个带引用的资料问答 Agent', ('Python', 'LangGraph', '向量检索'),
              ('用可公开的文档建立问答和拒答集合', '实现检索、证据校验和中断恢复', '记录命中率和失败案例')),
    'backend': ('做一个可测试的库存或预约 API', ('FastAPI', 'SQLite', 'pytest'),
                ('定义接口、幂等与失败响应', '实现数据库事务和业务校验', '提交 API 文档及并发与错误场景测试')),
    'data': ('用公开或合成订单做指标异常分析', ('SQL', 'Pandas', 'Power BI'),
             ('定义转化与留存指标并清洗数据', '用 SQL 拆解异常时间和细分用户', '交付查询脚本、看板与验证记录')),
    'product_ops': ('给一个虚构产品做用户反馈与增长复盘', ('Excel', 'SQL'),
                    ('将访谈和反馈转换为可验证假设', '定义转化漏斗与 A/B 测试指标', '用合成数据验证并补齐复盘')),
    'test': ('为一个可运行的 Web 项目建立回归评测', ('pytest', 'Playwright'),
             ('列出主要用户路径和边界', '实现接口、页面与失败恢复用例', '发布可复现的运行命令和缺陷记录')),
    'software': ('做一个可部署的小型资料管理工具', ('Git', 'Python', 'Docker'),
                 ('记录用户操作和数据边界', '实现核心功能并设计失败处理', '提供部署说明、测试和演示')),
}


def growth_plan(direction, gaps, transfer):
    role = roles().get(direction)
    if role:
        project, tools, steps = role['project'], role['tools'], role['steps']
    elif direction in TECH_PROJECTS:
        project, tools, steps = TECH_PROJECTS[direction]
    else:
        project, tools, steps = '', (), ()
    return {
        'transferable': transfer,
        'needs_evidence': gaps,
        'project': {'title': project, 'tools': tools, 'steps': steps,
                    'proof': '保存可分享的样例、方法、交付物与复核记录，并注明自己的贡献。'}
        if project and gaps else None,
    }
