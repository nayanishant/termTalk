"use client";

import { useEffect, useState } from "react";
import MobileBlocker from "@/components/MobileBlocker";

const MIN_WIDTH = 768;

export default function MobileBlockerWrapper({
  children,
}: {
  children: React.ReactNode;
}) {
  const [isMobile, setIsMobile] = useState(false);

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth < MIN_WIDTH);
    };

    handleResize();
    window.addEventListener("resize", handleResize);

    return () => window.removeEventListener("resize", handleResize);
  }, []);

  if (isMobile) {
    return <MobileBlocker />;
  }

  return <>{children}</>;
}
