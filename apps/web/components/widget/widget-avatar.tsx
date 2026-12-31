import { AvatarPicture } from "@/components/avatar-picture";
import { Avatar } from "@/components/ui/avatar";
import { cn } from "@/lib/utils";

export function WidgetAvatar({
  name,
  src,
  className,
}: {
  name: string;
  src: string;
  className?: string;
}) {
  return (
    <Avatar className={cn("size-7", className)}>
      <AvatarPicture
        src={src}
        initials={name.trim().charAt(0).toUpperCase()}
        className="text-xs"
      />
    </Avatar>
  );
}
