import { Link } from "react-router";
import { Button, EmptyState } from "web-shared";

export function NotFoundPage() {
  return (
    <EmptyState
      title="没有这个页面"
      action={
        <Button asChild>
          <Link to="/">回到商品首页</Link>
        </Button>
      }
    >
      <h1 className="sr-only">404</h1>
      链接可能已经失效，或者地址输错了。
    </EmptyState>
  );
}
