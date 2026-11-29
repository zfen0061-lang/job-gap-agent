# 第三方依赖与素材 / Third-party licenses

下表按 V2.1 的 Windows Python 3.13 干净安装记录，包括基础依赖和可选浏览器依赖。版本范围可能在其他平台解析到不同版本。项目源码使用 [PolyForm Noncommercial 1.0.0](../LICENSE)，第三方组件使用上游各自条款。

本仓库发布应用源码及测试素材。Python 包从其索引安装，发布附件不包含第三方包或解释器。有 BSD、MIT、Apache、MPL、PSF 等条款的包，在再分发时须保留适用的许可、版权和通知文件。Apache 包按需保留其 NOTICE。MPL 组件的再分发遵循相应的源码提供条件。下方列出的包由安装工具从上游独立获取。

| 组件 | 测试版本 | 上游声明的许可证 | 本项目使用范围 | 官方来源 |
| --- | --- | --- | --- | --- |
| aiosqlite | 0.22.1 | MIT License | 传递依赖 | [上游](https://pypi.org/project/aiosqlite/0.22.1/) |
| annotated-types | 0.8.0 | MIT | 传递依赖 | [上游](https://pypi.org/project/annotated-types/0.8.0/) |
| anyio | 4.16.0 | MIT | 传递依赖 | [上游](https://pypi.org/project/anyio/4.16.0/) |
| blinker | 1.9.0 | MIT License | 传递依赖 | [上游](https://pypi.org/project/blinker/1.9.0/) |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) | 传递依赖 | [上游](https://pypi.org/project/certifi/2026.11.20/) |
| charset-normalizer | 3.5.3 | MIT | 传递依赖 | [上游](https://pypi.org/project/charset-normalizer/3.5.3/) |
| click | 8.5.1 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/click/8.5.1/) |
| colorama | 0.4.6 | BSD License | 传递依赖 | [上游](https://pypi.org/project/colorama/0.4.6/) |
| distro | 1.9.0 | Apache Software License | 传递依赖 | [上游](https://pypi.org/project/distro/1.9.0/) |
| Flask | 3.1.3 | BSD-3-Clause | 基础直接依赖 | [上游](https://github.com/pallets/flask) |
| greenlet | 3.5.6 | MIT AND PSF-2.0 | 传递依赖 | [上游](https://pypi.org/project/greenlet/3.5.6/) |
| h11 | 0.16.0 | MIT License | 传递依赖 | [上游](https://pypi.org/project/h11/0.16.0/) |
| httpcore | 1.0.9 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/httpcore/1.0.9/) |
| httpcore2 | 2.16.2 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/httpcore2/2.16.2/) |
| httpx | 0.29.0 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/httpx/0.29.0/) |
| httpx2 | 2.16.2 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/httpx2/2.16.2/) |
| idna | 3.20 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/idna/3.20/) |
| itsdangerous | 2.2.0 | BSD License | 传递依赖 | [上游](https://pypi.org/project/itsdangerous/2.2.0/) |
| Jinja2 | 3.1.6 | BSD License | 传递依赖 | [上游](https://pypi.org/project/Jinja2/3.1.6/) |
| jiter | 0.19.0 | MIT | 传递依赖 | [上游](https://pypi.org/project/jiter/0.19.0/) |
| jsonpatch | 1.48 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/jsonpatch/1.48/) |
| jsonpointer | 3.12 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/jsonpointer/3.12/) |
| langchain-core | 1.8.5 | MIT License | 传递依赖 | [上游](https://pypi.org/project/langchain-core/1.8.5/) |
| langchain-protocol | 0.0.22 | MIT License | 传递依赖 | [上游](https://pypi.org/project/langchain-protocol/0.0.22/) |
| langgraph | 1.2.24 | MIT | 基础直接依赖 | [上游](https://github.com/langchain-ai/langgraph) |
| langgraph-checkpoint | 4.3.2 | MIT | 传递依赖 | [上游](https://pypi.org/project/langgraph-checkpoint/4.3.2/) |
| langgraph-checkpoint-sqlite | 3.1.3 | MIT | 基础直接依赖 | [上游](https://github.com/langchain-ai/langgraph/tree/main/libs/checkpoint-sqlite) |
| langgraph-prebuilt | 1.1.3 | MIT | 传递依赖 | [上游](https://pypi.org/project/langgraph-prebuilt/1.1.3/) |
| langgraph-sdk | 0.4.14 | MIT | 传递依赖 | [上游](https://pypi.org/project/langgraph-sdk/0.4.14/) |
| langsmith | 0.16.2 | MIT | 传递依赖 | [上游](https://pypi.org/project/langsmith/0.16.2/) |
| MarkupSafe | 3.0.4 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/MarkupSafe/3.0.4/) |
| openai | 2.54.0 | Apache-2.0 | 基础直接依赖 | [上游](https://github.com/openai/openai-python) |
| orjson | 3.13.0 | MPL-2.0 AND (Apache-2.0 OR MIT) | 传递依赖 | [上游](https://pypi.org/project/orjson/3.13.0/) |
| ormsgpack | 1.13.1 | Apache-2.0 OR MIT | 传递依赖 | [上游](https://pypi.org/project/ormsgpack/1.13.1/) |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | 传递依赖 | [上游](https://pypi.org/project/packaging/26.4/) |
| pillow | 13.0.0 | MIT-CMU | 传递依赖 | [上游](https://pypi.org/project/pillow/13.0.0/) |
| playwright | 1.65.2 | Apache-2.0 | 可选直接依赖 | [上游](https://github.com/microsoft/playwright-python) |
| pydantic | 2.14.4 | MIT | 基础直接依赖 | [上游](https://github.com/pydantic/pydantic) |
| pydantic_core | 2.50.5 | MIT | 传递依赖 | [上游](https://pypi.org/project/pydantic_core/2.50.5/) |
| pypdf | 6.21.4 | BSD-3-Clause | 基础直接依赖 | [上游](https://github.com/py-pdf/pypdf) |
| PyYAML | 6.0.4 | MIT License | 传递依赖 | [上游](https://pypi.org/project/PyYAML/6.0.4/) |
| reportlab | 4.5.1 | BSD-style (bundled LICENSE) | 基础直接依赖 | [上游](https://www.reportlab.com/opensource/) |
| requests | 2.34.2 | Apache Software License | 传递依赖 | [上游](https://pypi.org/project/requests/2.34.2/) |
| requests-toolbelt | 1.0.0 | Apache Software License | 传递依赖 | [上游](https://pypi.org/project/requests-toolbelt/1.0.0/) |
| sniffio | 1.3.1 | MIT License / Apache Software License | 传递依赖 | [上游](https://pypi.org/project/sniffio/1.3.1/) |
| sqlite-vec | 0.1.9 | MIT or Apache-2.0 (upstream README) | 传递依赖 | [上游](https://github.com/asg017/sqlite-vec) |
| tenacity | 9.2.1 | Apache-2.0 | 传递依赖 | [上游](https://pypi.org/project/tenacity/9.2.1/) |
| tqdm | 4.70.1 | MPL-2.0 AND MIT | 传递依赖 | [上游](https://pypi.org/project/tqdm/4.70.1/) |
| truststore | 0.10.5 | MIT | 传递依赖 | [上游](https://pypi.org/project/truststore/0.10.5/) |
| typing-inspection | 0.4.5 | MIT | 传递依赖 | [上游](https://pypi.org/project/typing-inspection/0.4.5/) |
| typing_extensions | 4.16.0 | PSF-2.0 | 传递依赖 | [上游](https://pypi.org/project/typing_extensions/4.16.0/) |
| urllib3 | 2.8.0 | MIT | 传递依赖 | [上游](https://pypi.org/project/urllib3/2.8.0/) |
| uuid_utils | 0.20.0 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/uuid_utils/0.20.0/) |
| websockets | 17.4 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/websockets/17.4/) |
| Werkzeug | 3.1.9 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/Werkzeug/3.1.9/) |
| xxhash | 4.1.0 | BSD-2-Clause | 传递依赖 | [上游](https://pypi.org/project/xxhash/4.1.0/) |
| zstandard | 0.25.0 | BSD-3-Clause | 传递依赖 | [上游](https://pypi.org/project/zstandard/0.25.0/) |

## 外部工具和项目素材

| 组件或素材 | 许可与来源 | 本次处理 |
| --- | --- | --- |
| Playwright 使用的 Chromium | Chromium 及其依赖的上游版权和 THIRD-PARTY NOTICES。 [Chromium 上游](https://chromium.googlesource.com/chromium/src/+/main/LICENSE) | 浏览器由用户另行安装。 |
| LibreOffice | 上游公布的 MPL 2.0 与组件条款。 [LibreOffice 许可](https://www.libreoffice.org/about-us/licenses/) | 用于保真导出，由用户另行安装。 |
| Poppler | Poppler 源码及分发组件按其上游许可。 [Poppler 上游](https://poppler.freedesktop.org/) | `pdftoppm` 仅从本机调用。 |
| 字体 | Web 使用系统字体。导出的 PDF 可能嵌入本机选定的字体。 | 仓库没有附带字体文件。分发生成文件需遵守适用的字体许可。 |
| Web JavaScript、CSS 和 UI | 当前实现使用原生 JS、HTML、CSS 和浏览器内置控件。 | 发行树未发现前端包、外部代码副本或第三方图标库。 |
| 演示与 DOCX/PDF 夹具 | 演示使用虚构档案。测试人像由样本脚本绘制。 [样本生成脚本](../tests/fixtures/de_fidelity/build_samples.py) | 保留供用户离线体验及复现。 |
| DeepSeek、Embedding 与模型 | DeepSeek 是可选 API 服务。成长资源使用技能标签和本地资源索引。 | 未分发模型权重或 Embedding 模型。使用 API 需遵守服务条款。 |
| 招聘与学习链接 | 链接指向雇主页面和上游资源。 [数据来源](DATA-SOURCES.md) | 当前发行版不附录用 JD 原文和未经确认可再分发的摘要。 |

仓库维护账户由 GitHub 确认为 `zfen0061-lang`，可见历史作者关联到该账户。维护账户提供管理身份，法律版权主体姓名待维护者补充。项目许可适用于维护者有权授权的代码。第三方版权和许可保留。
