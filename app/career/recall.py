"""Curated public vocabulary. The words never establish eligibility or skills."""

from concurrent.futures import Future
from threading import Lock


RELATED_ROLES = {
    'tech_support': ('test', 'software', 'backend'),
    'brand': ('product_ops', 'content', 'retail', 'trade'),
    'risk': ('investment', 'accounting', 'data'),
    'agent': ('software', 'backend', 'data'),
    'content': ('brand', 'product_ops', 'research_support'),
    'visual': ('brand', 'content', 'ux', 'trade'),
    'research_support': ('content', 'project_mgmt', 'public_affairs', 'hr'),
    'data': ('analytics_stats', 'investment', 'risk'),
}

ROLE_SYNONYMS = {
    'tech_support': (r'IT 运维|运维工程师|实施工程师|客户技术支持|Desktop Support|Service Desk|IT Operations|Application Support|Site Reliability', 'technical support', '技术支持'),
    'brand': (r'市场运营|市场推广|市场实习|社媒运营|品牌传播|市场营销|Marketing|Social Media|Brand Communications|Growth Creative', 'marketing', '市场营销'),
    'risk': (r'风险分析|信用分析|信贷风险|Risk Analysis|Risk Management|Credit Analyst|Credit Analysis|Risk Internship', 'risk', '风控'),
    'agent': (r'应用人工智能|AI Automation|Machine Learning Engineer|AI Research|Generative AI', 'AI', 'Agent'),
    'content': (r'内容运营|新媒体|社群运营|内容传播|公关传播|Content Operations|Content Creator|Editorial|Community (?:Associate|Manager|Intern)|Communications Intern|Social Media', 'content', '内容'),
    'visual': (r'视频编辑|视频内容|视觉内容|数字媒体|Video Editor|Motion Designer|Multimedia|Digital Media|Graphic Design|Video Producer', 'design', '视觉设计'),
    'research_support': (r'研究项目助理|研究实习|Research Support|Research Assistant|Research Coordinator|Research Internship|Archives Assistant', 'research', '研究助理'),
    'data': (r'数据运营|商业数据分析|Business Analyst|BI Analyst|Data Analytics|Data Scientist|Analyst, Data|Analytics Intern', 'analyst', '数据分析'),
    'analytics_stats': (r'统计建模|统计程序|Statistical Analyst|Statistical Programmer|Quantitative Analyst|Quantitative Research Intern|Biostatistician', 'statistic', '统计分析'),
    'investment': (r'投资运营|金融分析|估值分析|Investment Operations|Investment Analyst|Financial Analyst|Research Analyst', 'analyst', '金融分析'),
    'accounting': (r'财务分析|会计助理|Financial Analyst|Accounting Intern|FP&A', 'finance', '财务'),
    'product_ops': (r'用户运营|电商运营|销售运营|增长运营|Digital Marketing|Ecommerce Operations|Sales Operations|User Growth', 'operations', '用户运营'),
    'project_mgmt': (r'行政助理|项目助理|运营助理|Program Assistant|Programme Assistant|Administrative Assistant|Operations Coordinator', 'assistant', '运营'),
    'software': (r'初级开发|软件实习|软件工程|Software Intern|Junior Developer|Software Engineer', 'engineer', '开发'),
    'backend': (r'后端实习|后台开发|Backend Developer|Back-end Developer|API Engineer', 'backend', '后端'),
    'test': (r'软件测试|质量工程|测试工程师|QA Engineer|Software Quality|Quality Assurance|Test Intern', 'quality', '测试'),
}


class SearchSession:
    """Share unfiltered responses by exact request within a single recommendation run."""
    def __init__(self):
        self._lock = Lock()
        self._responses = {}

    def read(self, key, fetch):
        with self._lock:
            pending = self._responses.get(key)
            if pending is None:
                pending = Future()
                self._responses[key] = pending
                owner = True
            else:
                owner = False
        if owner:
            try:
                pending.set_result(fetch())
            except Exception as error:
                pending.set_exception(error)
        return pending.result(), not owner
