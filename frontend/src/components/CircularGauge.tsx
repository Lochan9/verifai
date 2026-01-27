import { useEffect, useState } from 'react';

interface CircularGaugeProps {
  value: number; // 0-100
  size?: number;
  strokeWidth?: number;
  label?: string;
  className?: string;
}

export function CircularGauge({ 
  value, 
  size = 160, 
  strokeWidth = 12,
  label = '',
  className = ''
}: CircularGaugeProps) {
  const [animatedValue, setAnimatedValue] = useState(0);
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (animatedValue / 100) * circumference;

  useEffect(() => {
    const duration = 1500;
    const startTime = Date.now();
    const startValue = 0;

    const animate = () => {
      const now = Date.now();
      const elapsed = now - startTime;
      const progress = Math.min(elapsed / duration, 1);
      
      // Easing function (ease-out)
      const easeOut = 1 - Math.pow(1 - progress, 3);
      const currentValue = startValue + (value - startValue) * easeOut;
      
      setAnimatedValue(currentValue);

      if (progress < 1) {
        requestAnimationFrame(animate);
      }
    };

    requestAnimationFrame(animate);
  }, [value]);

  const getColorClass = () => {
    if (animatedValue < 40) return 'low';
    if (animatedValue < 70) return 'medium';
    return 'high';
  };

  return (
    <div className={`luxury-gauge-container ${className}`} style={{ width: size, height: size }}>
      <svg className="luxury-gauge" width={size} height={size}>
        {/* Background circle */}
        <circle
          className="luxury-gauge-circle luxury-gauge-circle-bg"
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeDasharray={circumference}
          strokeDashoffset={0}
        />
        {/* Value circle */}
        <circle
          className={`luxury-gauge-circle luxury-gauge-circle-value ${getColorClass()}`}
          cx={size / 2}
          cy={size / 2}
          r={radius}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          style={{ transition: 'stroke-dashoffset 0.1s linear' }}
        />
      </svg>
      <div className="luxury-gauge-text">
        <div className="luxury-gauge-value">{animatedValue.toFixed(1)}%</div>
        {label && <div className="luxury-gauge-label">{label}</div>}
      </div>
    </div>
  );
}
