import { Boxes, ClipboardCheck, House, MessagesSquare, Tag, TicketPercent } from "lucide-react";

export const NAV = [
  { to: "/", label: "今天", icon: House },
  { to: "/approvals", label: "审批", icon: ClipboardCheck },
  { to: "/catalog", label: "商品", icon: Tag },
  { to: "/inventory", label: "库存", icon: Boxes },
  { to: "/promotions", label: "促销与活动", icon: TicketPercent },
  { to: "/assistant", label: "对话记录", icon: MessagesSquare },
];
