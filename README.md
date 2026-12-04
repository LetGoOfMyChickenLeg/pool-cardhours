# 卡时看板（GitHub Pages）

资源池机器卡时与 Job 卡时排行，静态页面，由 GitHub Actions 每天自动刷新。

## 页面

- `index.html`：融合页，顶部页签切换「资源池卡时 / Job 卡时」
- `pool_cardhours_hourly.html`：资源池机器卡时（按天 / 按小时，9:00–22:00）
- `pool_jobs_by_pool_day.html`：Job 卡时排行（按池 / 按天 / 按时段）

## 目录

```
scripts/                  抓取与生成脚本（纯标准库）
  config.py               配置：API、池列表、窗口天数
  store.py                按天读写 JSON、合并
  fetch_pool_days.py      增量抓取资源池快照
  fetch_job_days.py       增量抓取 Job 卡时（按池维度）
  build_page.py           合并历史，生成两个子页面和融合页 index 入口
  _tmp_gen11.py           资源池页面模板
  _tmp_gen12.py           Job 页面模板
  refresh_daily.py        串联上面三步
  crypt_util.py           页面数据加密（AES-256-CTR + HMAC-SHA256）
  pod_history_cli.py      API 客户端
pool_datebase/
  pool_days/              每天一个资源池快照 JSON（IP 已脱敏）
  job_days/               每天一个 Job 卡时 JSON（含池维度）
.github/workflows/daily.yml  每天 03:00（北京时间）从库内最后一天补抓到今天并提交
```

## 更新机制

1. Actions 每 UTC 19:00（北京 03:00）触发，也可在 Actions 页手动 `workflow_dispatch`
2. 向 `main` 推送改动 `scripts/**`、`pool_datebase/**` 或本 workflow 时自动触发一次（机器人自身的回推不会再次触发）
3. 从库内最后一天补抓至今天（含今天；库里没有数据时取最近 3 天），历史文件不动；今天尚无 9:00 后数据时不写空文件
4. 生成页面 → 提交 → Pages 自动发布

## 本地运行

```bash
cd scripts
python refresh_daily.py
cp ../pool_cardhours.html ../index.html   # 融合页入口
```

`build_page.py` 会额外生成 `pool_cardhours.html`（融合页），Actions 中会把它复制为 `index.html`，本地手动跑时需要自己执行这一步。

数据库默认是 `scripts/../pool_datebase`，可用环境变量覆盖：

- `PH_DB`：数据库目录
- `PH_OUT`：页面输出目录
- `PH_API`：数据 API 地址
- `PH_REFRESH_DAYS`：库为空时的回填天数
- `PH_MAX_BACKFILL_DAYS`：单次补抓天数上限（默认 31）
- `PH_PAGE_DAYS`：页面展示天数上限
- `PH_PAGE_PASSWORD`：页面访问密码，不设则生成不加密的页面

## 访问密码

两个子页面的数据在构建时加密，打开后需输入访问密码才能查看。

- 密码来自环境变量 `PH_PAGE_PASSWORD`；GitHub Actions 从仓库 secret `PAGE_PASSWORD` 注入
- 没配这个 secret 时 workflow 会直接失败，避免误发明文页面
- 加密：PBKDF2-SHA256 派生密钥 → AES-256-CTR 加密 → HMAC-SHA256 校验；构建端纯标准库，浏览器端用 WebCrypto 解密
- 本地预览加密页面需要走 `http://localhost`（WebCrypto 只在 HTTPS 或 localhost 下可用），不能直接双击 `file://` 打开
- 登录一次后写在 sessionStorage，同一标签页里的两个页签共享；关掉标签页即失效

这是前端加密，防的是拿到链接的随手访问。密文和代码都是公开的，密码强度不足时可被离线爆破，请使用较长的随机密码。

## 指标口径

- **利用率** = 快照卡时 ÷ 可用卡时；分母按每小时有效采样折算（缺帧、进行中的小时按 `帧数/12` 计），避免未走完的时段拉低结果
- **归因覆盖** = 已归因到具体 Job 的卡时 ÷ 全部 Pod 卡时，衡量归因完整度
- **占归因** = 单个 Job 卡时 ÷ 当前选中池的已归因卡时，衡量该 Job 在已归因用量中的占比
- **Pod 启动次数** 按 Pod 启动时刻落在哪个小时桶统计，页面按当前选中的日期 / 时段动态汇总；旧格式日文件没有小时桶，按该 Job 当天卡时占比回填
- 机器 IP 在**写盘时**就脱敏：末段主机号转两位十六进制并在末位前插入 `*`（如 `172.16.0.255` → `172.16.0.f*f`，主机号 11 → `172.16.0.0*b`），仓库和页面里都不存在原始主机号
- Job 的桶数组以稀疏形式存储（只保留非零的「位置 + 值」对），页面体积约为满量数组的 1/3
