# Anchorline

**Anchorline** 是一套本地运行的、可质疑和可回退的协作记忆工具。它帮助人和 AI 在长期合作中区分当前意图、经验、事实、观点、假设与历史版本，减少把旧结论当成新指令，也减少在方向已经偏离后继续投入。

这个项目由知序工坊的一次真实复盘发展而来。名字取自“锚点”这一含义，表示保留依据和可回到的版本，同时允许新的证据改变判断。

## 它解决什么问题

- 把“先聊聊”“请判断”“开始制作”“暂停”和“纠偏”分开处理
- 经验必须同时有适用条件、例外条件、正例和相似反例
- 事实、观点、假设和历史的权限不同，推断不会自动升级为事实
- 依据版本改变时，下游经验自动退出默认参考
- 质疑、停用、修订和回退都保留历史，不覆盖旧内容
- 项目复盘可记录上一版可用结果、验证依据、费用上限和返工情况
- 试算条件只用于当前预览，不会覆盖真实记录

## 它不是什么

Anchorline 是本地的外部记忆和检查器。它不是模型训练、智能体权限系统或事实裁判。规则匹配只能提供提示，不能替用户授权、替用户决定，也不能保证判断正确。真正重要的事实仍要由人核对。

## 隐私设计

- 默认只绑定 `127.0.0.1`
- 标准库实现，不调用云端 API，不上传输入
- 预览接口不保存输入
- 数据库和 JSON 备份都在本机，备份是明文，请放在私人位置
- 发布仓库不包含任何工作台数据库、聊天记录、客户资料或个人项目
- 备份恢复只允许写入一个不存在的新文件，不覆盖已有记录

## 快速开始

需要 Python 3.10 或更新版本。仓库根目录执行：

```bash
python -m anchorline.companion brief
python -m anchorline.companion selftest
python -m anchorline.companion check "这个方向你有什么想法？"
python -m anchorline.web
```

然后打开终端显示的本机地址，通常是 `http://127.0.0.1:18735/`。网页只有记忆浏览和“一句话预览”两个无保存入口。项目进展和记忆写入可以使用 `companion.py apply`，也可以把 `Book.event()` 集成到自己的本地工具中。

## CLI 例子

```bash
# 查看与当前话题相关的提示。输入不会保存
python -m anchorline.companion check "我没让你动手，先等等。"

# 运行边界和正反例测试
python -m anchorline.companion selftest

# 查看完整版本历史
python -m anchorline.companion show purpose

# 导出新备份文件，拒绝覆盖
python -m anchorline.companion export --out my-anchorline-backup.json

# 恢复到新的数据库文件
python -m anchorline.companion restore-copy my-anchorline-backup.json restored.sqlite3
```

写入事件必须带上读到的 `revision`。如果另一窗口已经写入，操作会返回冲突并拒绝覆盖。这个设计让用户重新核对，而不是悄悄丢掉另一份修改。

## 经验记录原则

一条经验至少应写清它何时适用、何时例外、正例、相似但不应触发的反例和依据。改变经验时写明新证据，必要时缩小范围或停用。对项目则保留验收条件、实际结果、验证依据和上一版可用结果。没有证据的想法可以保留为假设，但不会直接参与默认提醒。

## 开发与测试

```bash
python -m unittest discover -s tests -p "test_*.py" -v
python -m anchorline.companion selftest
```

测试覆盖意图边界、正反例、依赖失效、并发版本冲突、只读预览和备份恢复。

## 许可

MIT License。详见 [LICENSE](LICENSE)。
