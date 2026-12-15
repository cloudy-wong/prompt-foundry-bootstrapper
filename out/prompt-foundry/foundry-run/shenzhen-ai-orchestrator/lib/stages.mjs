// 交付物B · 阶段 DAG 读取与校验
import path from 'node:path';
import { KIT_ROOT, readJson, exists } from './util.mjs';

let cached = null;

export function validateStages(doc, kitRoot = KIT_ROOT) {
  const errors = [];
  const stages = doc?.stages;
  if (!Array.isArray(stages) || stages.length === 0) {
    return { errors: ['stages.json 缺少非空 stages 数组'], stages: [] };
  }
  const ids = new Set();
  for (const s of stages) {
    if (!s.id || !/^[a-z0-9][a-z0-9-]*$/i.test(s.id)) errors.push(`阶段 id 非法：${s.id}`);
    if (!s.title) errors.push(`阶段 ${s.id} 缺少 title`);
    if (!s.prompt) errors.push(`阶段 ${s.id} 缺少 prompt`);
    else if (!exists(path.join(kitRoot, 'orchestration', 'prompts', s.prompt))) {
      errors.push(`阶段 ${s.id} 的任务书不存在：${s.prompt}`);
    }
    if (ids.has(s.id)) errors.push(`阶段 id 重复：${s.id}`);
    ids.add(s.id);
    if (!Array.isArray(s.dependsOn)) errors.push(`阶段 ${s.id} dependsOn 必须是数组`);
    if (!Array.isArray(s.writes)) errors.push(`阶段 ${s.id} writes 必须是数组`);
    if (!s.gate || typeof s.gate !== 'object') errors.push(`阶段 ${s.id} 缺少 gate`);
    if (!s.budget || typeof s.budget !== 'object') errors.push(`阶段 ${s.id} 缺少 budget`);
  }
  const byId = Object.fromEntries(stages.map((s) => [s.id, s]));
  for (const s of stages) {
    for (const dep of s.dependsOn || []) {
      if (!byId[dep]) errors.push(`阶段 ${s.id} 依赖未知阶段 ${dep}`);
      if (dep === s.id) errors.push(`阶段 ${s.id} 不能依赖自身`);
    }
  }
  // 环检测
  const visiting = new Set();
  const visited = new Set();
  const visit = (id) => {
    if (visited.has(id)) return;
    if (visiting.has(id)) {
      errors.push(`阶段依赖存在环：${id}`);
      return;
    }
    visiting.add(id);
    for (const dep of byId[id]?.dependsOn || []) visit(dep);
    visiting.delete(id);
    visited.add(id);
  };
  for (const id of ids) visit(id);
  const orders = stages.map((s) => s.order);
  if (orders.some((o) => typeof o !== 'number')) errors.push('每个阶段都需要数值 order');
  if (new Set(orders).size !== orders.length) errors.push('阶段 order 不能重复');
  return { errors, stages };
}

export async function loadStages(kitRoot = KIT_ROOT) {
  if (cached && kitRoot === KIT_ROOT) return cached;
  const file = path.join(kitRoot, 'orchestration', 'stages.json');
  const doc = await readJson(file);
  const { errors, stages } = validateStages(doc, kitRoot);
  if (errors.length) throw new Error(`stages.json 校验失败：\n- ${errors.join('\n- ')}`);
  const normalized = stages
    .map((s) => ({
      ...s,
      dependsOn: s.dependsOn || [],
      writes: s.writes || [],
      parallelGroup: s.parallelGroup || null,
      strictWrites: s.strictWrites !== false,
      repairs: s.repairs,
      finalVerification: s.finalVerification === true,
      gate: s.gate || {},
    }))
    .sort((a, b) => a.order - b.order);
  if (kitRoot === KIT_ROOT) cached = normalized;
  return normalized;
}

export function stageById(stages, id) {
  const s = stages.find((x) => x.id === id);
  if (!s) throw new Error(`未知阶段：${id}`);
  return s;
}

export function doneIds(state) {
  return new Set(Object.entries(state.stages || {}).filter(([, v]) => v.status === 'done').map(([k]) => k));
}
