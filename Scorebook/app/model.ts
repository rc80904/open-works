export const skills = ["listening", "reading", "writing", "speaking"] as const;
export type Skill = typeof skills[number];
export const labels: Record<Skill, string> = { listening: "听力", reading: "阅读", writing: "写作", speaking: "口语" };
export type CountedSkill = "listening" | "reading";
export const hasCorrectCount = (skill: Skill): skill is CountedSkill =>
  skill === "listening" || skill === "reading";

// Minimum correct answers for each reference band from 9.0 down to 2.5.
const correctThresholds: Record<CountedSkill, readonly number[]> = {
  listening: [39, 37, 35, 32, 30, 26, 23, 18, 16, 13, 10, 8, 6, 4],
  reading: [39, 37, 35, 33, 30, 27, 23, 19, 15, 13, 10, 8, 6, 4],
};

// The linked IDP tables publish Listening down to 4.0 and Academic Reading down to 2.5.
export const publishedBandMinimum = { listening: 4, reading: 2.5 };

export const referenceBandRanges = correctThresholds.listening.map((_, index) => {
  const range = (skill: CountedSkill) => {
    const minimum = correctThresholds[skill][index];
    const maximum = index === 0 ? 40 : correctThresholds[skill][index - 1] - 1;
    return `${minimum}–${maximum}`;
  };
  return { band: 9 - index / 2, listening: range("listening"), reading: range("reading") };
});

export function estimateBand(skill: CountedSkill, correct: number): number | null {
  if (!Number.isInteger(correct) || correct < 0 || correct > 40) return null;
  if (correct < 4) return [0, 1, 1.5, 2][correct];
  return 9 - correctThresholds[skill].findIndex(minimum => correct >= minimum) / 2;
}
export type Entry = { id: string; date: string; type: string; source: string; duration: number | null; note: string; method: string; scores: Record<Skill, number | null>; correct: {listening: number | null; reading: number | null}; createdAt: string };
export type Settings = { target: number; examDate: string; weeklyHours: string };
export const defaults: Settings = {target: 6.5, examDate: "", weeklyHours: ""};
export const types = ["单项练习", "完整模考", "正式考试"];
export const methods = ["自评", "教师批改", "平台评分", "官方成绩"];
export const overall = (e: Entry) => skills.every(k => e.scores[k] !== null) ? Math.round(skills.reduce((s,k) => s + e.scores[k]!,0) / 4 * 2) / 2 : null;
const dateOK = (v: unknown): v is string => typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v) && !isNaN(Date.parse(v + "T00:00:00Z")) && new Date(v + "T00:00:00Z").toISOString().slice(0,10) === v;
export function validateEntry(v: any): Omit<Entry,"id"|"createdAt"> {
 if(!v || !dateOK(v.date) || !types.includes(v.type)) throw new Error("请填写有效的日期和练习类型。");
 const scores = {} as Entry["scores"];
 for(const k of skills) {const n=v.scores?.[k];if(n!==null && (typeof n!=="number" || !Number.isFinite(n) || n<0 || n>9 || n*2%1!==0)) throw new Error("分数须为 0–9，间隔 0.5；未练习的科目请留空。");scores[k]=n;}
 if(skills.every(k=>scores[k]===null)) throw new Error("请至少登记一个科目的分数。");
 if(v.type!=="单项练习" && skills.some(k=>scores[k]===null)) throw new Error("完整模考与正式考试需要填写四科成绩。");
 if(!methods.includes(v.method)) throw new Error("请选择评分方式。");
 if(typeof v.source!=="string" || v.source.length>200 || typeof v.note!=="string" || v.note.length>3000) throw new Error("题目来源限 200 字，备注限 3000 字。");
 if(v.duration!==null && (!Number.isInteger(v.duration) || v.duration<1 || v.duration>1440)) throw new Error("用时须为 1–1440 分钟。");
 const correct={listening:null,reading:null} as Entry["correct"];
 for(const k of ["listening","reading"] as const) {const n=v.correct?.[k]??null;if(n!==null && (!Number.isInteger(n)||n<0||n>40||scores[k]===null)) throw new Error("答对题数须为 0–40 的整数，并填写对应科目分数。");correct[k]=n;}
 return {date:v.date,type:v.type,source:v.source.trim(),duration:v.duration,note:v.note.trim(),method:v.method,scores,correct};
}
export function validateSettings(v:any):Settings {
 if(!v || typeof v.target!=="number" || !Number.isFinite(v.target) || v.target<0 || v.target>9 || v.target*2%1!==0 || (v.examDate!=="" && !dateOK(v.examDate)) || typeof v.weeklyHours!=="string" || (v.weeklyHours!=="" && (!Number.isFinite(Number(v.weeklyHours)) || Number(v.weeklyHours)<0 || Number(v.weeklyHours)>168))) throw new Error("请检查目标分数、考试日期和每周学习时间。");
 return {target:v.target,examDate:v.examDate,weeklyHours:v.weeklyHours};
}
