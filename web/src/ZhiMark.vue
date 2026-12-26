<template>
  <svg viewBox="0 0 100 100" class="join-icon" aria-hidden="true" width="68" height="68">
    <defs>
      <filter id="join-ink" x="-25%" y="-25%" width="150%" height="150%" color-interpolation-filters="sRGB">
        <feGaussianBlur stdDeviation="3" />
        <feColorMatrix values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 18 -8" />
      </filter>
    </defs>
    <g fill="#126453" filter="url(#join-ink)">
      <rect width="100" height="100" rx="28" />
      <circle cx="16" cy="50" r="16" />
      <circle cx="84" cy="50" r="16" />
    </g>
    <path
      pathLength="1"
      d="M11 69C25 69 29 40 44 40C57 40 63 61 89 61M17 79C47 81 55 41 84 41"
      fill="none"
      stroke="#fffcf1"
      stroke-width="7"
      stroke-linecap="round"
    />
    <circle cx="64" cy="24" r="9" fill="#ffda91" />
  </svg>
</template>
<style>
.join-icon {
  overflow: visible;
}
.join-icon rect,
.join-icon circle {
  transform-box: fill-box;
  transform-origin: center;
}
.join-icon rect {
  animation: ink-pool 0.8s var(--bounce);
}
.join-icon g circle {
  animation: ink-join 0.63s var(--drift);
}
.join-icon g circle + circle {
  --from: 43px;
}
.join-icon > circle {
  animation: ink-sun 0.64s var(--bounce) 0.26s backwards;
}
.join-icon path {
  stroke-dasharray: 1;
  animation: ink-path 0.9s var(--drift) 0.15s backwards;
}

@keyframes ink-pool {
  0% {
    transform: scale(0.21);
    rx: 50px;
  }
  45% {
    transform: scale(0.94, 0.69);
    rx: 39px;
  }
  100% {
    transform: scale(1);
    rx: 28px;
  }
}
@keyframes ink-join {
  from {
    transform: translateX(var(--from, -43px)) scale(0.65);
  }
}
@keyframes ink-sun {
  from {
    transform: translateY(14px) scale(0.15);
    opacity: 0;
  }
}
@keyframes ink-path {
  from {
    stroke-dashoffset: 1;
    opacity: 0;
  }
  to {
    stroke-dashoffset: 0;
    opacity: 1;
  }
}

.brand .join-icon {
  height: 36px;
  width: 36px;
  overflow: visible;
}
@media (max-width: 760px) {
  .brand .join-icon {
    height: 31px;
    width: 31px;
  }
}
</style>
