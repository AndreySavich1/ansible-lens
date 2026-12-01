import { cn } from "@/lib/utils";
import mask from "@/assets/logo-mask.png";

export function BrandLogo({
  className,
  alt = "Ansible Lens",
}: {
  className?: string;
  alt?: string;
}) {
  return (
    <span
      role="img"
      aria-label={alt}
      className={cn("inline-block size-6 shrink-0 bg-primary", className)}
      style={{
        WebkitMaskImage: `url(${mask})`,
        maskImage: `url(${mask})`,
        WebkitMaskRepeat: "no-repeat",
        maskRepeat: "no-repeat",
        WebkitMaskPosition: "center",
        maskPosition: "center",
        WebkitMaskSize: "contain",
        maskSize: "contain",
      }}
    />
  );
}
