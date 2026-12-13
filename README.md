# Lumen 插件 · Lumen plugins

这里是 Lumen 插件市场的插件。每个插件都是一个 Python 文件，格式和 CodeTools 自带的插件完全一样。插件市场完全免费：没有付费插件，也不收任何费用。

These are the plugins of Lumen's plugin market. Each one is a single Python file in the same format as CodeTools' built-in
plugins. The market is free: there are no paid plugins and nothing costs money.

## 用户怎么获取 · Getting a plugin

在 Lumen 里打开 **插件 → 插件市场**，挑一个，点 **安装**。Lumen 会先下载文件，核对 sha256，再把作者、版本、它能做什么、
有没有通过检查都给你看（想看代码也能看），你同意后才装进你自己的插件文件夹。有新版本时只会提示，不会自己更新。

In Lumen, open **Plugins → Plugin market** and press **Install**. Lumen downloads the file, checks its sha256, and shows its
author, version, what it may do and whether it passed the checks (its code too, on request); it is installed only after you
say yes. New versions are offered, never installed on their own.

## 怎么做一个插件 · Making one

1. 复制 `plugins/count-kinds/` 当起点：`plugin.py` 是插件本身，`manifest.json` 说明它是谁写的、第几版、需要什么权限。
2. 插件格式见 `sdk/kit.py`：一个 `PLUGIN = Plugin(...)`，若干 `Action`，每个 Action 有它的 `Field`、做事的函数和一个**真实的样例**。
   用到文件的样例要写 `_setup(out)`，在 `out` 里先做出样例文件——检查时样例里的路径必须在它自己的文件夹里。
3. 只用 Python 标准库和 Pillow。会改动用户文件（改名、移动）的动作写 `changes=True`，并在 manifest 里声明 `change-files`。
4. 本地检查：

   ```bash
   pip install pillow pytest
   python tools/check.py plugins/你的插件
   ```

   在 Lumen 里也可以直接试：把 `plugin.py` 放进插件文件夹（插件 → 我的插件 → 插件文件夹），点“再读一遍”；
   或者 `python codetools.py try plugin.py`。

Copy `plugins/count-kinds/` to start. `plugin.py` is the plugin, `manifest.json` says who wrote it, its version and the
permissions it needs. Only the standard library and Pillow. Check it with `python tools/check.py plugins/<yours>`.

### manifest.json

```json
{
  "id": "md-toc",
  "name": "Markdown 目录",
  "description": "一两句话说它做什么（最多 300 字）",
  "names": {"en": "Markdown contents"},
  "descriptions": {"en": "What it does, in English"},
  "author": "你的名字或 GitHub 账号",
  "version": "1.0.0",
  "license": "MIT",
  "permissions": ["read-files"]
}
```

| 权限 · permission | 意思 · meaning |
|---|---|
| `read-files` | 读取用户选的文件或文件夹 · reads files or folders the user picks |
| `change-files` | 改名、移动或改动用户自己的文件（每次运行前窗口都会先问）· changes the user's own files (asked before each run) |
| `network` | 联网 · uses the internet |
| `programs` | 运行电脑上的其它程序 · starts other programs |

每个插件都可以在自己的结果文件夹（`out`）里随意写文件，这不需要声明。 Writing into its own output folder needs no permission.

## 不允许的 · Not allowed

- 删除结果文件夹以外的文件（`os.remove`、`shutil.rmtree`、`unlink` 等只能用在由 `out` 得到的路径上）。要整理，就移动并先列出计划。
- 没有声明就联网，或运行其它程序。
- `eval`、`exec`、`compile`、`__import__`、`ctypes`、`importlib`、`pickle` 等。
- 收集或上传用户的数据、广告、收费、挖矿，以及任何假装做了其实没做的事。
- 一个插件文件夹里只放 `plugin.py`、`manifest.json`、`screenshot.png`（可选）、`README.md`（可选），插件文件不超过 200 KB。

No deleting outside the output folder, no undeclared network or programs, no eval/exec/ctypes and the like, no collecting or
uploading the user's data, no ads, no charges, nothing that pretends to work.

`tools/check.py` 会读代码找出这些问题，并在样例上真的运行每个动作。它只是第一道检查，不能证明一个插件是安全的：
每个提交都由维护者读过代码后才会合并。

## 怎么提交 · Submitting

1. Fork 这个仓库，在 `plugins/<你的 id>/` 里放 `plugin.py` 和 `manifest.json`（可以再加一张 `screenshot.png`）。
2. 本地跑 `python tools/check.py plugins/<你的 id>`，全部通过。
3. 开一个 Pull Request，说明这个插件解决什么问题。GitHub Actions 会自动检查。
4. 维护者读过代码、合并后，`index.json` 会自动重建，插件就出现在 Lumen 的插件市场里。更新时把 `version` 加一，再开一个 Pull Request。

Fork, add `plugins/<id>/plugin.py` and `manifest.json`, pass `tools/check.py`, open a pull request. After a maintainer has read
it and merged it, `index.json` is rebuilt and the plugin appears in Lumen's market. To update, raise `version` and open another
pull request.

## 文件 · Files

- `plugins/<id>/` — 每个插件一个文件夹 · one folder per plugin
- `sdk/kit.py` — 插件格式（和 CodeTools 的 kit.py 相同）· the plugin format
- `tools/check.py` — 检查，并生成 `index.json`（`--export 文件夹` 会把索引和插件文件一起导出给网站）· checks and builds the index
- `index.json` — 市场的索引：每个通过检查的插件、它的权限和每个文件的 sha256 · the market's index
- `tests/` — 检查本身的测试 · tests of the checks
