import { Laptop2 } from "lucide-react";

// Shown by MobileBlockerWrapper on screens too narrow for the layout.
export default function MobileBlocker() {
  return (
    <div className="fixed inset-0 z-[9999] bg-background flex flex-col items-center justify-center p-6 text-center">
      <div className="max-w-md space-y-6">
        <Laptop2 className="w-16 h-16 mx-auto text-teal" />
        <p className="text-secondaryText">
          TermTalk needs a wider screen. Please use a tablet in landscape, or a computer.
        </p>
      </div>
    </div>
  );
}
