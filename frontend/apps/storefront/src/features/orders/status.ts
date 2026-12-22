const LABELS: Record<string, string> = { CONFIRMED: "已确认", PENDING: "待确认", CANCELLED: "已取消" };

export const orderStatusLabel = (status: string) => LABELS[status] ?? "处理中";
