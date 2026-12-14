"""Create a Git-friendly testing knowledge tree. IDs travel with directories."""
import argparse
import json
from pathlib import Path

GROUPS = {
    '测试业务知识': [
        ('业务术语与对象', '统一术语、对象标识和字段含义'),
        ('角色与权限', '记录角色、可见范围和操作条件'),
        ('业务流程', '记录参与者、主流程和异常分支'),
        ('业务规则与约束', '记录规则来源、适用范围和例外'),
        ('业务状态与流转', '记录状态、触发条件和禁止的转换'),
        ('上下游依赖', '记录外部系统、数据流向和依赖条件')],
    '测试模型知识': [
        ('场景与测试点', '将需求条目映射到场景、风险和测试点'),
        ('输入域与组合', '记录等价类、边界值和组合约束'),
        ('决策表与状态模型', '用条件组合和转换路径推导覆盖集'),
        ('页面与控件模型', '描述页面结构和稳定定位依据，关联 assets/pages'),
        ('AW与流程模型', '描述单操作契约和组合关系，关联 assets/aw 和 assets/flows'),
        ('断言与预期模型', '明确判定依据、计算口径和可观察结果')],
    '测试执行知识': [
        ('环境与版本', '记录部署条件、依赖和版本差异'),
        ('账号与资源调度', '记录角色需求、共享和互斥规则，不保存凭据'),
        ('数据准备与清理', '记录数据构造、归属、清理和核对方法'),
        ('用例执行与回归', '记录套件选择、执行顺序和回归条件'),
        ('故障定位与恢复', '记录执行异常、证据位置和人工恢复条件')],
    '测试质量知识': [
        ('质量标准与准出', '记录验收条件、阻断项和例外决策'),
        ('覆盖分析与度量', '记录覆盖范围、指标分母和未覆盖风险'),
        ('缺陷模式与根因', '整理复现条件、根因和防复发测试'),
        ('版本复盘与改进', '记录经验、改进责任和后续验证结果')],
}


def categories():
    for index, (group, (name, scope)) in enumerate(
            ((g, entry) for g, entries in GROUPS.items() for entry in entries), 1):
        yield f'K{index:02}', group, name, scope


def inspect_tree(base):
    expected = {key for key, *_ in categories()}
    if {p.name for p in base.iterdir() if p.is_dir()} != set(GROUPS):
        raise ValueError('Expected four knowledge groups')
    paths = {}
    for group in GROUPS:
        folders = [p for p in (base / group).iterdir() if p.is_dir()]
        if not folders:
            raise ValueError(f'Empty group: {group}')
        for folder in folders:
            key = json.loads((folder / '_category.json').read_bytes())['id']
            if key not in expected or key in paths:
                raise ValueError(f'Unknown or duplicate category: {key}')
            paths[key] = folder.relative_to(base).as_posix()
    if expected != set(paths):
        raise ValueError(f'Missing categories: {sorted(expected - set(paths))}')
    return dict(sorted(paths.items()))


def initialize(root):
    base = root / 'knowledge'
    if base.exists() and any(base.iterdir()):
        return inspect_tree(base)
    for key, group, name, scope in categories():
        folder = base / group / name
        folder.mkdir(parents=True, exist_ok=False)
        with (folder / '_category.json').open('x', encoding='utf8') as stream:
            json.dump({'id': key, 'scope': scope}, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    return inspect_tree(base)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['init', 'check'])
    parser.add_argument('project', type=Path)
    args = parser.parse_args()
    try:
        if not args.project.is_dir():
            raise ValueError('Select an existing project directory')
        paths = initialize(args.project) if args.action == 'init' else inspect_tree(args.project / 'knowledge')
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(paths, indent=2))
