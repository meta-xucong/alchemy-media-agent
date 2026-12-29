# Alchemy 备份盘自动清理

发布成功时由 guarded-vps-activate 保留本次切换前的回滚快照。独立的主机定时任务每 15 分钟补查一次，覆盖人工发布跳过收尾步骤的情况。发布预检保持只读。

定时任务仅处理 /var/backups/alchemy 里的标准 pr29 快照。保留项按正在运行的版本定位，名称中的版本是切换目标，内容是切换前的数据。仅当该快照唯一、完整且比所有待清理快照更新时，才清理旧快照。服务异常、没有可用回滚版本、挂载异常、目录混入其他文件或被进程引用时停止。遇到发布锁或维护标记时跳过本轮。

## 主机维护

使用已验证的同一 Git 提交，在 /usr/local/lib/alchemy/backup-retention 下保留以下相对路径。目录及文件由 root 管理，禁止其他用户写入。

- scripts/vps_backup_rotation.py
- scripts/vps_prune_backup_snapshots.py
- ops/vps-release/verify-backup-mount.sh

先在 VPS 上运行只读检查。

```sh
python3 -IB /usr/local/lib/alchemy/backup-retention/scripts/vps_backup_rotation.py
```

检查保留项和数量后，将 ops/vps-release/alchemy-backup-retention.cron 以 root 所有、0644 权限安装到 /etc/cron.d/alchemy-backup-retention。带 --apply 的调用会立即执行同一清理规则。守护程序使用现有 cron，应用发布不会覆盖它。更新时应重新核对上述文件与定时任务版本。

用 journalctl -t alchemy-backup-retention 查看清理结果和异常。每条清理操作记录在备份盘的 vps-backup-snapshot-retirement.jsonl。移出 cron 配置文件即可暂停后续定时执行，无须重启应用。已删除的旧快照不可通过停用定时任务恢复。

旧的手工压缩包、运行环境归档及其他业务目录不在定时任务范围内。若预检空间仍不足，先检查实际占用和清理日志，不得牺牲当前回滚点或降低预检阈值。
