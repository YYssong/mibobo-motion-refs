# mibobo-motion-refs

mibobo 画布「动画参考」页（`canvas.mibobo.top/motion`）用的目录：网上 Remotion 和 HyperFrames 的现成动画、组件、模板、社区项目。**只收录、标注来源，不镜像代码**，客户在页面上挑一个，把一段话复制给自己的 AI，AI 去原作者那里取代码。

每天北京时间 03:17 由 GitHub Actions（`.github/workflows/daily.yml`）跑 `scripts/build.py`，结果有变化就提交 `data/motion-refs.json`。画布 nginx 的 `/motion-refs.json` 转发 `raw.githubusercontent.com/<本仓库>/main/data/motion-refs.json` 并缓存 1 小时，所以**本仓库必须是公开仓库**，名字改了要同步改画布的 `nginx.conf`。

## 来源

| 来源 | 怎么取 | 条目 |
|---|---|---|
| [HyperFrames registry](https://github.com/heygen-com/hyperframes)（Apache-2.0） | `registry/registry.json` + 每个条目的 `registry-item.json` | 动画片段、组件、示例 |
| [HyperFrames 官方宣传片](https://github.com/heygen-com/hyperframes-launches)（Apache-2.0） | 解析 `README.md` 表格 + 每个工程目录的 `meta.json` | 商业发布/宣传片完整模板 |
| [html-video 模板库](https://github.com/nexu-io/html-video)（Apache-2.0） | `templates/*/template.html-video.yaml` | 自媒体/科普/数据/海报模板 |
| [Editor Pro Max](https://github.com/Hainrixz/editor-pro-max)（MIT） | 解析 `src/Root.tsx` 里的 `<Composition>` | TikTok/Reels/Shorts/口播/播客模板 |
| [RVE Remotion 模板库](https://github.com/reactvideoeditor/remotion-templates)（MIT） | 解析 `README.md` 分类表 + `templates/*.tsx` | 图表/片头/字幕/转场等 81 个模板 |
| [Remotion 官方模板](https://www.remotion.dev/templates) | GitHub API 列 `remotion-dev` 下 `template-*` 仓库 | 模板 |
| [remocn](https://github.com/Remocn/remocn)（MIT） | `registry/{remocn,remocn-templates,remocn-ui,remocn-icons}/registry.json` | 组件、模板、图标 |
| [snapcn](https://github.com/shadcn-labs/snapcn)（MIT） | `public/r/registry.json` | 组件 |
| [Remotion Bits](https://github.com/av/remotion-bits)（许可证取 npm 上写的） | `registry.json` | 组件 |
| GitHub 社区项目 | 搜索 `topic:remotion`、`topic:hyperframes` 和名字/简介里带这两个词的仓库，`stars:>=20`，不要 fork | 社区项目 |
| [awesome-remotion](https://github.com/jacksonwuu/awesome-remotion)（CC0） | 解析 `readme.md` 里模板、组件、示例、完整项目、动画、字幕、案例几节的链接；GitHub 仓库同样要 20 星 | 社区项目、资源链接 |
| LottieFiles | 写死一条链接 | 资源链接 |

辅助类条目（`registry:lib`、util、hook）不收。

## 去重

1. 同一个 id，或同一个链接从两个来源进来，留先出现的（来源按上表顺序）。
2. 只有链接的资源条目（网站、模板介绍页），已经有同名模板或仓库的，去掉。
3. 不同来源里同名的动画：同一个框架只留第一个；不同框架合成一张卡片，另一个版本放进 `alt`（页面上显示「也有 Remotion 版」）。同一来源里重名的不合并（是不同的东西）。

## 出错时

某个来源失败：沿用前一天该来源的条目，`sources[].ok=false` 并带错误信息。条目总数比前一天少三分之一以上：不写文件，脚本退出码 1，Actions 失败（GitHub 会给仓库主人发邮件）。

## 中文简介

`scripts/translate.py` 用 mibobo 的 `/v1/chat/completions` 把英文简介翻成中文，按原文哈希缓存在 `data/zh-cache.json`，每段只翻一次。需要仓库 secret `MIBOBO_TRANSLATE_KEY`（建议单独建一个限额很小的令牌），模型用仓库变量 `MIBOBO_TRANSLATE_MODEL`，不设就是 `gpt-6.2-sol`。没有 key 时目录照常更新，新条目先显示英文。整个目录（约 1900 段、23 万英文字符）全翻一遍约 6 万输入 token、8 万输出 token，之后每天只翻新增的。

## 预览

`daily.yml` 在目录之后按来源并行渲染预览（`render/run.py <来源>`），只渲染新增的、或来源文件变了的条目（按 git 对象 id 判断），每个来源一次最多 `MAX_RENDERS` 个、最多跑 5 小时，剩下的第二天接着做。条目多的来源分片并行：HyperFrames 3 台、remocn 4 台 runner，每台渲染待做列表里每隔 n 个取一个（环境变量 `SHARD=i/n`，产物名 `previews-<来源>.s<i>`）；公开仓库的 Actions 不收费，渲染也不用 token。产物：两份整段动画最长 6 秒（长的最多加速 2.5 倍）的 mp4（`<名字>.hd.mp4` 最宽 960 px，卡片小窗和放大窗口都优先播清晰版；`<名字>.mp4` 480 px 备用），以及一张最宽 960 px、取在动画后段的高清 jpg（`pv: 2`）。manifest 里没有 `hd` 的旧预览会重新渲染一次；已有 `hd` 但封面仍是旧版的可用 `render/upgrade_posters.py` 直接从 `hd.mp4` 重抽高清封面。remocn 的 composition 是 1280×720，用 `--scale=0.75` 渲染到 960 px；三处取帧都几乎没有明暗变化的算空白，不要。`render/merge.py` 把结果合进 `previews` 分支的 `<来源>/<名字>.{mp4,hd.mp4,jpg}` 和 `manifest.json`（失败的记下来，同一版本 14 天内不重试；目录里没了的条目连文件一起删）。

| 来源 | 怎么渲染 |
|---|---|
| HyperFrames | `npx hyperframes render`：区块渲染它自己的 html，组件渲染自带的 `demo.html`，示例渲染整个目录 |
| HyperFrames 官方宣传片 | 有现成 mp4 的直接转码；其余用 `git lfs pull --include=<dir>/**` 按需拉素材再 `npx hyperframes render` |
| html-video 模板库 | `npx hyperframes render templates/<名字>/source` |
| RVE Remotion 模板库 | 生成聚合 root 导入 `templates/*.tsx` 默认导出，按 960×540 打包一次再逐个 `remotion render` |
| Editor Pro Max | 用仓库自带 `src/index.ts` 打包一次，按 `--scale=0.5` 渲染 8 个无需外置实拍视频的模板 |
| remocn | 复制 `render/remocn-root.tsx`（每个组件一个 composition，用文档预览的默认参数，最长 10 秒）和 `render/remocn-config.ts`（把 tsconfig paths 变成 webpack alias）进去，打包一次再逐个 `remotion render` |
| snapcn | 有官方演示视频的（`lib/demo-manifest.json`）直接下载 `media.snapcn.dev/demos/<名字>.mp4`；其余用 `render/snapcn-render-many.mts`（照 snapcn 自己的 `render-one.mts`，打包一次渲染多个） |
| Remotion Bits | 为 `docs/src/bits/examples/` 下的示例生成一个 root，放进它的 `demo/` 项目里打包渲染；只有组件、没有示例文件的条目没有预览 |

手动跑一次可以在 Actions 页点 `Run workflow`，`max_renders` 填每个来源最多渲染几个（分片时是每片）。只想马上更新目录和中文简介时，取消勾选 `previews`：这样的运行不排在正在渲染的运行后面。

## 本机运行

```bash
GITHUB_TOKEN=$(gh auth token) python3 scripts/build.py
```

只用 Python 标准库。约 2 分钟（HyperFrames 要取 456 个文件，GitHub 搜索约 40 次请求）。环境变量 `MIN_STARS` 改收录门槛，`MAX_TRANSLATE` 限制一次最多翻多少段。
