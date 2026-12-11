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

export const PLAN_TEMPLATES: Record<
  BusinessKind,
  { label: string; subtitle: string; href: string }
> = {
  cabinet: {
    label: "工商业柜测试方案模板",
    subtitle: "首页 + 分表章节（工作表名即章节标题）",
    href: "/api/cabinet-plans/input-template",
  },
  boost: {
    label: "升压一体机测试方案模板",
    subtitle: "首页 + 11 个标准测试项分类工作表",
    href: "/api/boost/input-template",
  },
  aio: {
    label: "All in One 测试方案模板",
    subtitle: "All in One 储能一体机测试方案标准表",
    href: "/api/product-plans/aio/input-template",
  },
  "battery-box": {
    label: "电池箱测试方案模板",
    subtitle: "电池箱测试方案标准表",
    href: "/api/product-plans/battery-box/input-template",
  },
};
