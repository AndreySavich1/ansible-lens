import { cn } from "@/lib/utils";
import logo from "@/assets/logo.png";

export function BrandLogo({
  className,
  alt = "Ansible Lens",
}: {
  className?: string;
  alt?: string;
}) {
  return <img src={logo} alt={alt} className={cn("size-6 shrink-0 rounded-sm", className)} />;
}
