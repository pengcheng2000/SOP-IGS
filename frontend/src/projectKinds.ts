export type ProductPlanKind = "aio" | "battery-box";
export type BusinessKind = "cabinet" | "boost" | ProductPlanKind;
export type DocumentKind = "report" | "plan";

export const BUSINESSES: {
  value: BusinessKind;
  label: string;
  subtitle: string;
  documents: DocumentKind[];
}[] = [
  { value: "cabinet", label: "工商业柜", subtitle: "工商业储能户外柜相关测试", documents: ["report", "plan"] },
  { value: "boost", label: "升压一体机", subtitle: "升压一体机相关测试", documents: ["plan"] },
  { value: "aio", label: "All in One", subtitle: "All in One 储能一体机相关测试", documents: ["plan"] },
  { value: "battery-box", label: "电池箱", subtitle: "电池箱相关测试", documents: ["plan"] },
];

export const DOCUMENTS: { value: DocumentKind; label: string }[] = [
  { value: "report", label: "测试报告" },
  { value: "plan", label: "测试方案" },
];
