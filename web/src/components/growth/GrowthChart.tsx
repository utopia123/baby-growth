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

  const p3 = data.reference.map((row) => [row.age_months, row.p3]);
  const p50 = data.reference.map((row) => [row.age_months, row.p50]);
  const p97 = data.reference.map((row) => [row.age_months, row.p97]);
  const band = data.reference.map((row) => [row.age_months, row.p3, row.p97]);
  const measured = data.points.map((point) => [
    Number(point.age_months_corrected.toFixed(3)),
    point.value,
  ]);

  const option = {
    animation: false,
    tooltip: {
      trigger: 'axis',
      formatter: (raw: unknown) => {
        const list = raw as Array<{
          seriesName: string;
          value: number[];
          axisValue: number;
        }>;
        if (!list.length) return '';
        const lines = list
          .filter((item) => ['实测', 'P50', 'P3', 'P97'].includes(item.seriesName))
          .map((item) => `${item.seriesName}：${item.value[1]} ${unit}`);
        return `矫正月龄 ${list[0].axisValue}<br/>${lines.join('<br/>')}`;
      },
    },
    legend: { data: ['实测', 'P50', 'P3', 'P97'], top: 6, left: 'center', itemGap: 14 },
    grid: { left: 50, right: 22, top: 46, bottom: 46 },
    xAxis: {
      type: 'value',
      name: '矫正月龄(月)',
      nameLocation: 'middle',
      nameGap: 26,
      min: 0,
      max: data.cutoff_months || 24,
    },
    yAxis: { type: 'value', name: unit, scale: true },
    series: [
      {
        // 参考带：用 custom 系列逐点画矩形，避免堆叠在数值轴上算歪
        name: '参考带',
        type: 'custom',
        silent: true,
        z: 1,
        data: band,
        renderItem: (params, api) => {
          const low = api.coord([api.value(0), api.value(1)]);
          const high = api.coord([api.value(0), api.value(2)]);
          const plotWidth = (params.coordSys as unknown as { width: number }).width;
          const step = plotWidth / Math.max(data.reference.length - 1, 1);
          return {
            type: 'rect',
            shape: {
              x: low[0] - step / 2,
              y: high[1],
              width: step + 1,
              height: Math.max(low[1] - high[1], 0),
            },
            style: { fill: 'rgba(88, 200, 174, 0.16)' },
          };
        },
      },
      {
        name: 'P3',
        type: 'line',
        data: p3,
        showSymbol: false,
        lineStyle: { color: '#9fd9cc', type: 'dashed', width: 1.5 },
      },
      {
        name: 'P97',
        type: 'line',
        data: p97,
        showSymbol: false,
        lineStyle: { color: '#9fd9cc', type: 'dashed', width: 1.5 },
      },
      {
        name: 'P50',
        type: 'line',
        data: p50,
        showSymbol: false,
        lineStyle: { color: '#3aa77f', width: 2 },
      },
      {
        name: '实测',
        type: 'line',
        data: measured,
        smooth: true,
        symbolSize: 7,
        lineStyle: { color: '#ff8a6b', width: 3 },
        itemStyle: { color: '#ff8a6b', borderColor: '#fff', borderWidth: 2 },
      },
    ],
  } as EChartsOption;

  return (
    <ReactECharts
      key={`${props.unit}-${data.points.length}-${data.reference.length}`}
      option={option}
      notMerge
      lazyUpdate={false}
      style={{ height: 400, width: '100%' }}
    />
  );
}
