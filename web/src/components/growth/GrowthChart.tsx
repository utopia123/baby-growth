// ECharts 曲线：实测点 + P3/P50/P97 参考带，X 轴为矫正月龄（R-09）
import type React from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';
import type { CurveData } from '../../types';
import EmptyState from '../common/EmptyState';

export default function GrowthChart(props: {
  data: CurveData;
  unit: string;
}): React.ReactElement {
  const { data, unit } = props;
  if (data.reference.length === 0) {
    return <EmptyState emoji="📊" message="WHO 参考数据尚未导入，请在设置页确认初始化完成。" />;
  }

  // 参考带用两条堆叠序列实现：透明下限 + 半透明 (P97-P3) 区间
  const p3Lower = data.reference.map((row) => [row.age_months, row.p3]);
  const bandWidth = data.reference.map((row) => [
    row.age_months,
    Number((row.p97 - row.p3).toFixed(3)),
  ]);
  const p50 = data.reference.map((row) => [row.age_months, row.p50]);
  const measured = data.points.map((point) => [
    Number(point.age_months_corrected.toFixed(3)),
    point.value,
  ]);

  const option = {
    animationDuration: 400,
    tooltip: {
      trigger: 'axis',
      formatter: (raw: unknown) => {
        const list = raw as Array<{
          seriesName: string;
          value: [number, number];
          axisValue: number;
        }>;
        if (!list.length) return '';
        const lines = list
          .filter((item) => !item.seriesName.startsWith('参考带'))
          .map((item) => `${item.seriesName}：${item.value[1]} ${unit}`);
        return `矫正月龄 ${list[0].axisValue}<br/>${lines.join('<br/>')}`;
      },
    },
    legend: { data: ['实测', 'P50', 'P3', 'P97'], bottom: 0 },
    grid: { left: 52, right: 24, top: 28, bottom: 52 },
    xAxis: {
      type: 'value',
      name: '矫正月龄(月)',
      min: 0,
      max: data.cutoff_months || 24,
      nameLocation: 'middle',
      nameGap: 30,
    },
    yAxis: { type: 'value', name: unit, scale: true },
    series: [
      {
        name: '参考带下限',
        type: 'line',
        stack: 'who-band',
        data: p3Lower,
        symbol: 'none',
        lineStyle: { opacity: 0 },
        areaStyle: { opacity: 0 },
        silent: true,
        tooltip: { show: false },
      },
      {
        name: '参考带',
        type: 'line',
        stack: 'who-band',
        data: bandWidth,
        symbol: 'none',
        lineStyle: { opacity: 0 },
        areaStyle: { color: 'rgba(64, 158, 110, 0.16)' },
        silent: true,
        tooltip: { show: false },
      },
      {
        name: 'P3',
        type: 'line',
        data: p3Lower,
        symbol: 'none',
        lineStyle: { color: '#8bb9a0', type: 'dashed' },
      },
      {
        name: 'P50',
        type: 'line',
        data: p50,
        symbol: 'none',
        lineStyle: { color: '#2f8f5b', width: 2 },
      },
      {
        name: 'P97',
        type: 'line',
        data: data.reference.map((row) => [row.age_months, row.p97]),
        symbol: 'none',
        lineStyle: { color: '#8bb9a0', type: 'dashed' },
      },
      {
        name: '实测',
        type: 'line',
        data: measured,
        smooth: true,
        symbolSize: 8,
        lineStyle: { color: '#d97706', width: 2.5 },
        itemStyle: { color: '#d97706' },
      },
    ],
  } as EChartsOption;

  return <ReactECharts option={option} notMerge style={{ height: 380 }} />;
}
