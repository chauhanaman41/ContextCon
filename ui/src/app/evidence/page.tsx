import report from "../../content/samples/seed-101.json";
import { EvidenceView } from "@/components/evidence-view";

export default function Evidence() {
  return <EvidenceView report={report} />;
}
