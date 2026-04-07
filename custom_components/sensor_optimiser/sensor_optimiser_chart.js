class SensorOptimiserChart extends HTMLElement {
  setConfig(config) {
    this.config = config;
    this.entity_id = config.entity;
  }

  set hass(hass) {
    this.hass = hass;
    this.render();
  }

  getCardSize() {
    return 4;
  }

  render() {
    if (!this.hass || !this.entity_id) {
      this.innerHTML = '<div style="padding: 16px; color: red;">Entity not found</div>';
      return;
    }

    const entity = this.hass.states[this.entity_id];
    if (!entity) {
      this.innerHTML = '<div style="padding: 16px; color: red;">Entity not configured</div>';
      return;
    }

    const historyData = entity.attributes.history_data || [];

    if (historyData.length === 0) {
      this.innerHTML = '<div style="padding: 16px;">Waiting for data collection...</div>';
      return;
    }

    // Build the card
    this.innerHTML = `
      <ha-card>
        <div style="padding: 16px;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
            <h2 style="margin: 0; font-size: 18px;">${entity.attributes.friendly_name || this.entity_id}</h2>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
              <button data-range="15min" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px;">15m</button>
              <button data-range="1h" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px;">1h</button>
              <button data-range="6h" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px;">6h</button>
              <button data-range="1d" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px;">1d</button>
              <button data-range="7d" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px; font-weight: bold; border-color: #00ff88;">7d</button>
              <button data-range="30d" style="padding: 6px 12px; border: 1px solid #ddd; background: #fff; cursor: pointer; border-radius: 4px;">30d</button>
            </div>
          </div>
          <div id="chart" style="width: 100%; height: 400px;"></div>
          <div id="legend" style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-top: 16px; font-size: 12px;">
          </div>
        </div>
      </ha-card>
    `;

    // Add event listeners
    const buttons = this.querySelectorAll('button');
    buttons.forEach(btn => {
      btn.addEventListener('click', (e) => {
        buttons.forEach(b => b.style.fontWeight = 'normal');
        buttons.forEach(b => b.style.borderColor = '#ddd');
        e.target.style.fontWeight = 'bold';
        e.target.style.borderColor = '#00ff88';
        this.updateChart(historyData, e.target.dataset.range);
      });
    });

    // Initial chart render with 7 days
    this.updateChart(historyData, '7d');
  }

  updateChart(historyData, timeRange) {
    const cutoff = this.getCutoffDate(timeRange);
    const filteredData = historyData.filter(point => {
      const pointDate = new Date(point.timestamp);
      return pointDate >= cutoff;
    });

    if (filteredData.length === 0) {
      document.getElementById('chart').innerHTML = '<div style="padding: 20px; text-align: center; color: #999;">No data for this time range</div>';
      return;
    }

    // Prepare series
    const series = this.buildSeries(filteredData);

    // Render chart
    this.renderApexChart(series, filteredData);

    // Render legend
    this.renderLegend(filteredData);
  }

  getCutoffDate(timeRange) {
    const now = new Date();
    switch (timeRange) {
      case '15min': return new Date(now - 15 * 60 * 1000);
      case '1h': return new Date(now - 60 * 60 * 1000);
      case '6h': return new Date(now - 6 * 60 * 60 * 1000);
      case '1d': return new Date(now - 24 * 60 * 60 * 1000);
      case '7d': return new Date(now - 7 * 24 * 60 * 60 * 1000);
      case '30d': return new Date(now - 30 * 24 * 60 * 60 * 1000);
      default: return new Date(now - 7 * 24 * 60 * 60 * 1000);
    }
  }

  buildSeries(data) {
    const series = [];
    const sensorColors = {};
    const sensorIndex = {};
    let colorIdx = 0;

    // Colors for sensors (vibrant neon palette)
    const colors = ['#FF006E', '#00D9FF', '#FFBE0B', '#FB5607', '#8338EC', '#3A86FF', '#FF006E', '#00FF88'];

    // First pass: collect all unique sensors
    const allSensors = new Set();
    data.forEach(point => {
      if (point.raw_values) {
        Object.keys(point.raw_values).forEach(sensor => allSensors.add(sensor));
      }
    });

    // Assign colors to sensors
    allSensors.forEach(sensor => {
      sensorColors[sensor] = colors[colorIdx % colors.length];
      sensorIndex[sensor] = colorIdx;
      colorIdx++;
    });

    // Add average line (neon green)
    series.push({
      name: 'Average (Mittelwert)',
      data: data.map(point => ({
        x: new Date(point.timestamp).getTime(),
        y: point.avg !== null ? parseFloat(point.avg).toFixed(1) : null,
      })),
      type: 'line',
      stroke: { width: 3, dashArray: 0 },
      color: '#00FF88',
    });

    // Add sensor lines (dotted)
    allSensors.forEach(sensor => {
      series.push({
        name: this.formatSensorName(sensor),
        data: data.map(point => ({
          x: new Date(point.timestamp).getTime(),
          y: point.raw_values && point.raw_values[sensor]
            ? parseFloat(point.raw_values[sensor]).toFixed(1)
            : null,
        })),
        type: 'line',
        stroke: { width: 2, dashArray: 5 },
        color: sensorColors[sensor],
      });
    });

    return series;
  }

  renderApexChart(series, data) {
    const chartContainer = document.getElementById('chart');
    if (!chartContainer) return;

    // Load ApexCharts from CDN
    if (!window.ApexCharts) {
      const script = document.createElement('script');
      script.src = 'https://cdnjs.cloudflare.com/ajax/libs/apexcharts/3.45.0/apexcharts.min.js';
      script.onload = () => this.drawChart(series, data);
      document.head.appendChild(script);
    } else {
      this.drawChart(series, data);
    }
  }

  drawChart(series, data) {
    const chartContainer = document.getElementById('chart');
    if (!chartContainer) return;

    const options = {
      chart: {
        type: 'line',
        height: 400,
        toolbar: { show: false },
        background: 'transparent',
      },
      stroke: {
        curve: 'smooth',
      },
      xaxis: {
        type: 'datetime',
        labels: { format: 'HH:mm' },
      },
      yaxis: {
        labels: {
          formatter: (val) => val ? val.toFixed(1) : '—',
        },
      },
      tooltip: {
        x: { format: 'dd.MM.yyyy HH:mm' },
        y: {
          formatter: (val) => val ? val.toFixed(2) : '—',
        },
      },
      legend: {
        show: true,
        position: 'bottom',
        fontSize: 12,
      },
      grid: {
        borderColor: '#f0f0f0',
      },
    };

    // Clear container
    chartContainer.innerHTML = '';

    // Create and render chart
    const chart = new window.ApexCharts(chartContainer, {
      ...options,
      series,
    });
    chart.render();
  }

  renderLegend(data) {
    const legendContainer = document.getElementById('legend');
    if (!legendContainer) return;

    const allSensors = new Set();
    data.forEach(point => {
      if (point.raw_values) {
        Object.keys(point.raw_values).forEach(sensor => allSensors.add(sensor));
      }
    });

    const colors = ['#FF006E', '#00D9FF', '#FFBE0B', '#FB5607', '#8338EC', '#3A86FF', '#FF006E', '#00FF88'];
    let colorIdx = 0;

    let html = `
      <div style="display: flex; align-items: center; gap: 8px;">
        <div style="width: 20px; height: 3px; background: #00FF88;"></div>
        <span><strong>Average (Mittelwert)</strong></span>
      </div>
    `;

    allSensors.forEach((sensor, idx) => {
      const color = colors[(idx) % colors.length];
      html += `
        <div style="display: flex; align-items: center; gap: 8px;">
          <div style="width: 20px; height: 3px; background: ${color}; border-top: 3px dashed ${color};"></div>
          <span>${this.formatSensorName(sensor)}</span>
        </div>
      `;
    });

    legendContainer.innerHTML = html;
  }

  formatSensorName(sensorId) {
    // Convert 'sensor.wohnzimmer_temperatur' to 'Wohnzimmer Temperatur'
    return sensorId
      .replace('sensor.', '')
      .replace(/_/g, ' ')
      .split(' ')
      .map(word => word.charAt(0).toUpperCase() + word.slice(1))
      .join(' ');
  }
}

customElements.define('sensor-optimiser-chart', SensorOptimiserChart);
