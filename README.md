# TG Finder

Telegram 公开资源目录与搜索服务（FastAPI + SQLite）。商业版试运营候选，尚未完成生产数据库及部署版本验收。

## 本地隔离验证

使用 Python 3.12，在仓库根目录执行：

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export DATABASE_PATH="$PWD/data/local-test.db"
export ADMIN_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m unittest discover -s tests -v
uvicorn app:app --host 127.0.0.1 --port 8000
```

不要将本地测试数据库指向生产数据库。浏览器打开 http://127.0.0.1:8000；只读检查 /health、/api/meta、/api/collection-status。测试发现数量应与 GitHub Actions 的 V7 tests 工作流核对；不能将零测试视为通过。

## 部署与安全

现有 Dockerfile 使用 Python 3.12，启动 Web 服务、周期采集、备份以及可选机器人。优先复用现有部署，不新增付费服务。配置：

- DATABASE_PATH：持久化私有卷中的 SQLite 文件（容器默认 /app/data/tg_finder.db）。
- ADMIN_KEY：独立高强度随机密钥，仅在部署平台的秘密变量中保存；默认值不允许管理员登录。
- PORT：平台分配的端口，默认 8000。
- ENABLE_V7=1：启用 V7 采集流程；BOT_TOKEN 仅在需要机器人时配置。
- BACKUP_DIR：私有持久化备份目录，默认数据库旁 backups；BACKUP_KEEP 默认 2（范围 1–30）。备份脚本会轮换旧快照，生产验收期间不要手动触发。

不要提交密钥、数据库或备份，不要把密钥放在 URL 中。采集仅限允许公开访问的资源，遵守限流。

## 试运营验收清单

1. 固定候选 Git commit SHA，下载该提交的源码归档；记录 SHA 和归档校验值。
2. 对同一 SHA 确认回归测试全部通过，并核对部署平台实际构建提交。/health 的 revision 必须与候选完整 SHA 一致（Railway Git 构建环境提供 RAILWAY_GIT_COMMIT_SHA）；1.0.0 不是提交一致性的证明。
3. 只读访问 /health、/api/meta、/api/collection-status，核对服务、持久卷及资源统计。
4. 不带密钥访问 /api/admin/operational-health 应被拒绝；授权运维人员通过 HTTPS 和 x-admin-key 请求头检查该接口，核实 SQLite quick_check 结果。不要输出凭证；缺少凭证或检查未执行均不能记为通过。若要在生产探测中使用授权检查，需将已配置的 PROBE_ADMIN_KEY Secret 映射至该步骤的同名环境变量；绝不在日志中输出密钥。探测输出 release_accepted 仅在数据库、持久卷和版本均核实时为 true。
5. 广告订单、模拟支付、VIP、邀请和恢复测试只在隔离测试环境执行；不执行真实收款或生产写入。
6. 记录生产入口、固定版本、测试链接、备份恢复验证和剩余限制，再决定是否交付。中文占比与资源总量属于独立增长目标，不阻塞软件交付。

## 已有验收证据（2026-12-17）

候选代码 90c3867424676065c70e248882e4257b712befb6 的 [V7 tests](https://github.com/2629620307/tg-finder/actions/runs/49692415984) 运行 48 项测试；[生产探测](https://github.com/2629620307/tg-finder/actions/runs/49950380018) 显示健康检查及匿名后台拦截正常，但数据库检查缺少凭证。上述记录不代表后续提交已通过测试，也不代表正式交付。
