import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  api,
  ApiError,
  Button,
  describeError,
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  Textarea,
  toast,
  type StagedChangeDetail,
} from "web-shared";
import { DiffList } from "./ChangeParts";

export type Decision = "approve" | "reject";

function conflictCopy(error: unknown): string {
  if (error instanceof ApiError && error.code === "STALE_TARGET_VERSION")
    return "这条变更没有生效：提交之后，目标数据又被改过。已为你刷新当前数据，请让助手重新拟一份方案。";
  if (error instanceof ApiError && error.status === 409)
    return "这次操作没有生效：变更已经过期，或者已经被处理过。已为你刷新最新状态。";
  return `这次操作没有完成，变更状态没有改动。${describeError(error)}`;
}

export function DecisionDialog({
  change,
  decision,
  targetName,
  onClose,
  onDecided,
  onFailed,
}: {
  change: StagedChangeDetail;
  decision: Decision;
  targetName: string;
  onClose: () => void;
  onDecided: () => void;
  onFailed: (message: string) => void;
}) {
  const client = useQueryClient();
  const [note, setNote] = useState("");
  // 每次打开对话框是一次决定；同一次决定的重试沿用同一个键。
  const [idempotencyKey] = useState(() => crypto.randomUUID());
  const approve = decision === "approve";
  const verb = approve ? "批准" : "拒绝";

  // 审批始终由人工从公开业务 API 发起，不复用 Agent 的内部服务通道。
  const decide = useMutation({
    mutationFn: () =>
      api<StagedChangeDetail>(`/merchant/changes/${change.id}/${decision}`, {
        method: "POST",
        idempotencyKey,
        body: note.trim() ? { note: note.trim() } : {},
      }),
    onSuccess: (next) => {
      client.setQueryData(["change", change.id], next);
      toast.success(approve ? "已批准，变更已生效" : "已拒绝，没有改动任何数据");
      onDecided();
      onClose();
    },
    onError: (error) => {
      onFailed(conflictCopy(error));
      onClose();
    },
    onSettled: () => {
      for (const key of ["changes", "change", "products", "inventory", "marketing", "analytics"])
        void client.invalidateQueries({ queryKey: [key] });
    },
  });

  return (
    <Dialog open onOpenChange={(open) => !open && !decide.isPending && onClose()}>
      <DialogContent showCloseButton={false}>
        <DialogHeader className="text-left">
          <DialogTitle>{approve ? "批准并立即生效？" : "拒绝这条变更？"}</DialogTitle>
          <DialogDescription>{targetName}</DialogDescription>
        </DialogHeader>
        {approve && (
          <div className="max-h-[40dvh] overflow-y-auto">
            <DiffList change={change} />
          </div>
        )}
        <label className="space-y-1.5">
          <span className="text-sm text-muted-foreground">备注（选填，会保留在记录里）</span>
          <Textarea value={note} maxLength={1000} onChange={(event) => setNote(event.target.value)} />
        </label>
        <DialogFooter>
          <Button variant="outline" disabled={decide.isPending} onClick={onClose}>
            再想想
          </Button>
          <Button
            variant={approve ? "default" : "destructive"}
            className={approve ? "bg-ai hover:bg-ai/90" : undefined}
            disabled={decide.isPending}
            onClick={() => decide.mutate()}
          >
            {decide.isPending ? "正在提交…" : `确认${verb}`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
