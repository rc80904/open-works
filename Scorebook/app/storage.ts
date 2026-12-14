import {defaults,validateEntry,validateSettings,type Entry,type Settings} from "./model.ts";

const key = "scorebook.records.v1";
type Store = {records: Entry[], settings: Settings};

export function readData(): Store {
  const raw = localStorage.getItem(key);
  if (raw === null) return {records: [], settings: defaults};
  const data = JSON.parse(raw);
  const records: Entry[] = data.records.map((row: Entry) => {
    if (typeof row.id !== "string" || typeof row.createdAt !== "string") throw Error("记录格式错误");
    return {...validateEntry(row), id: row.id, createdAt: row.createdAt};
  });
  records.sort((a,b) => b.date.localeCompare(a.date) || b.createdAt.localeCompare(a.createdAt));
  return {records, settings: validateSettings(data.settings)};
}

export async function writeData(method: string, input: any) {
  const data = readData();
  if (method === "DELETE") {
    data.records = data.records.filter(row => row.id !== input.id);
  } else if (input.action === "settings") {
    data.settings = validateSettings(input.settings);
  } else if (input.action === "import") {
    const ids = new Set(data.records.map(row => row.id));
    for (const row of input.records) {
      const id = typeof row.id === "string" && row.id ? row.id : crypto.randomUUID();
      if (ids.has(id)) continue;
      data.records.push({...validateEntry(row),id,createdAt:typeof row.createdAt === "string" ? row.createdAt : new Date().toISOString()});
      ids.add(id);
    }
    if (input.settings) data.settings = validateSettings(input.settings);
  } else if (method === "PUT") {
    const row = data.records.find(row => row.id === input.id);
    if (!row) throw Error("记录已移除，请刷新。");
    Object.assign(row,validateEntry(input.record));
  } else {
    data.records.push({...validateEntry(input.record),id:crypto.randomUUID(),createdAt:new Date().toISOString()});
  }
  localStorage.setItem(key, JSON.stringify(data));
}
