import type { BoostConfig, SourceDocument, SourceFileSummary, SourceItem } from "../boost/types";
import type { ProductPlanKind } from "../../projectKinds";

export type ProductPlanConfig = BoostConfig & {
  product_kind: ProductPlanKind;
  product_label: string;
};

export type ProductPlanProject = {
  id: string;
  product_kind: ProductPlanKind;
  product_type: string;
  business_type: ProductPlanKind;
  document_kind: "plan";
  name: string;
  description: string;
  revision: number;
  fields: Record<string, string>;
  resolved_fields: Record<string, string>;
  field_sources: Record<
    string,
    { kind: "excel" | "supplement" | "missing"; cell: string; source_file_id: string | null }
  >;
  source_file: SourceFileSummary | null;
  status: string;
  updated_at: string;
};

export type ProductPlanDocument = SourceDocument & {
  extra: {
    fields: Record<string, { value: string; source: string }>;
    references: string[];
    environment?: SourceItem;
    instruments?: SourceItem;
  };
};
