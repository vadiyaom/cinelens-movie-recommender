import { useCallback, useState } from "react";

/**
 * Tracks active slow-starting requests (pending past WAKE_NOTICE_DELAY_MS)
 * so Render/Neon cold-start wake banners stay visible without flickering.
 */
export function useWakeTimer() {
  const [slowCount, setSlowCount] = useState(0);

  const onSlowStart = useCallback((isSlow) => {
    setSlowCount((prev) => Math.max(0, prev + (isSlow ? 1 : -1)));
  }, []);

  return {
    isWaking: slowCount > 0,
    onSlowStart
  };
}
