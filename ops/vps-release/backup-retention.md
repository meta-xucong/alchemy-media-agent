# Alchemy 发布后的备份盘和系统盘自动清理

发布成功时由 guarded-vps-activate 保留本次切换前的回滚快照。独立的主机定时任务每 15 分钟补查一次，覆盖人工发布跳过收尾步骤的情况。发布预检保持只读。

## 清理范围

备份盘只处理 /var/backups/alchemy 里的标准 pr29 快照。保留项按正在运行的版本定位，名称中的版本是切换目标，内容是切换前的数据。仅当该快照唯一、完整且比所有待清理快照更新时，才清理旧快照。服务异常、没有可用回滚版本、挂载异常、目录混入其他文件或被进程引用时停止。遇到发布锁或维护标记时跳过本轮。

定时任务带 --system-cleanup，只有一个快照时也会核验系统盘收尾是否完成。核实当前版、上一版、回滚快照和服务健康后，复用发布流程的清理脚本。保留当前版、上一版和所有容器引用的镜像。只移除可确认早于上一版的 Alchemy 候选镜像及无引用、内容可重建的受管发布目录。pip 和 APT 下载缓存先检查挂载、链接和占用，再用各自的工具清理。用户数据、模型文件、其他仓库镜像、独有的环境配置和未确认的构建残留不自动删除。

全部完成后才将版本组合及快照标识原子写入 /var/backups/alchemy/.last-system-cleanup-v1。同一次切换已有完成记录且只剩保留快照时直接退出。遇到占用或不明文件会记录 partial 并留待下次检查，持续出现时需核查日志。新版本切换后自动重新检查。

## 主机维护

使用已验证的同一 Git 提交，在 /usr/local/lib/alchemy/backup-retention 下保留以下相对路径。目录及文件由 root 管理，禁止其他用户写入。

- scripts/vps_backup_rotation.py
- scripts/vps_prune_backup_snapshots.py
- scripts/vps_post_release_cleanup.py
- scripts/vps_archive_inactive_runtime.py
- ops/vps-release/verify-backup-mount.sh

先在 VPS 上运行只读检查。

```sh
python3 -IB /usr/local/lib/alchemy/backup-retention/scripts/vps_backup_rotation.py --system-cleanup
```

检查保留项和数量后，将 ops/vps-release/alchemy-backup-retention.cron 以 root 所有、0644 权限安装到 /etc/cron.d/alchemy-backup-retention。只读检查列出镜像及发布目录候选项，缓存占用在实际清理前检查。带 --apply --system-cleanup 执行定时任务的同一规则。单独使用 --apply 仍只处理备份盘。守护程序使用现有 cron，应用发布不会覆盖它。更新时应重新核对上述文件与定时任务版本。

用 journalctl -t alchemy-backup-retention 查看清理结果和异常。每条快照清理操作记录在备份盘的 vps-backup-snapshot-retirement.jsonl。移出 cron 配置文件即可暂停后续定时执行，无须重启应用。停用定时任务无法恢复已删除的文件。

旧的手工压缩包、运行环境归档及其他业务目录不在定时任务范围内。若预检空间仍不足，先检查实际占用和清理日志，不得牺牲当前回滚点或降低预检阈值。
