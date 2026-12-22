import { Boxes, FilePenLine, Megaphone, Tags, TicketPercent } from "lucide-react";
import type { ChangeType, IconType, Tone } from "web-shared";

export const CHANGE_KINDS: Record<ChangeType, { icon: IconType; tone: Tone }> = {
  PRODUCT_UPDATE: { icon: FilePenLine, tone: "info" },
  VARIANT_PRICE_UPDATE: { icon: Tags, tone: "ok" },
  INVENTORY_ADJUST: { icon: Boxes, tone: "warn" },
  PROMOTION_UPSERT: { icon: TicketPercent, tone: "violet" },
  CAMPAIGN_UPSERT: { icon: Megaphone, tone: "violet" },
};
