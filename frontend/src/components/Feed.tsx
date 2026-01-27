import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import type { InvoiceListItem } from '../api/types';
import { FaExclamationTriangle, FaChartLine, FaBrain, FaEye } from 'react-icons/fa';

interface Insight {
  id: string;
  type: 'anomaly' | 'confidence' | 'trend' | 'fraud';
  title: string;
  message: string;
  action?: {
    label: string;
    link: string;
  };
  severity: 'high' | 'medium' | 'low';
  timestamp: Date;
}

interface FeedProps {
  invoices: InvoiceListItem[];
}

export function Feed({ invoices }: FeedProps) {
  const insights = useMemo(() => {
    const generatedInsights: Insight[] = [];
    const now = new Date();
    const last48Hours = new Date(now.getTime() - 48 * 60 * 60 * 1000);
    const last30Days = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);

    // 1. Anomaly Detection: Duplicate invoices from same vendor
    const vendorDuplicateMap = new Map<string, { invoices: InvoiceListItem[]; count: number }>();
    invoices.forEach((inv) => {
      if (inv.vendor_name && inv.created_at) {
        const invDate = new Date(inv.created_at);
        if (invDate >= last48Hours) {
          const existing = vendorDuplicateMap.get(inv.vendor_name) || { invoices: [], count: 0 };
          existing.invoices.push(inv);
          existing.count += 1;
          vendorDuplicateMap.set(inv.vendor_name, existing);
        }
      }
    });

    vendorDuplicateMap.forEach((data, vendorName) => {
      if (data.count > 1) {
        const duplicates = data.invoices.filter((inv) => {
          const errors = inv.validation_errors || [];
          return errors.some((err: Record<string, unknown>) => {
            const errStr = typeof err === 'string' ? err : JSON.stringify(err);
            return errStr.toLowerCase().includes('duplicate');
          });
        });

        // Trigger if vendor has multiple invoices OR if any are duplicates
        if (duplicates.length >= 1 || data.count >= 2) {
          generatedInsights.push({
            id: `anomaly-${vendorName}`,
            type: 'anomaly',
            title: 'Anomaly Detected',
            message: duplicates.length > 0 
              ? `Vendor ${vendorName} has submitted ${duplicates.length} duplicate invoice${duplicates.length > 1 ? 's' : ''} in the last 48 hours.`
              : `Vendor ${vendorName} has submitted ${data.count} invoices in the last 48 hours.`,
            action: {
              label: 'Review Now',
              link: `/vendors?search=${encodeURIComponent(vendorName)}`
            },
            severity: duplicates.length > 0 ? 'high' : 'medium',
            timestamp: new Date()
          });
        }
      }
    });

    // 2. Confidence Alert: Low OCR confidence
    invoices.forEach((inv) => {
      if (inv.ocr_confidence_avg != null && inv.ocr_confidence_avg < 80 && inv.invoice_number) {
        generatedInsights.push({
          id: `confidence-${inv.id}`,
          type: 'confidence',
          title: 'Confidence Alert',
          message: `Invoice ${inv.invoice_number} has low extraction confidence (${inv.ocr_confidence_avg.toFixed(1)}%). Manual review recommended.`,
          action: {
            label: 'View Details',
            link: `/invoices/${inv.id}`
          },
          severity: inv.ocr_confidence_avg < 50 ? 'high' : inv.ocr_confidence_avg < 65 ? 'medium' : 'low',
          timestamp: new Date(inv.created_at)
        });
      }
    });

    // 3. Fraud Score Alert
    invoices.forEach((inv) => {
      if (inv.fraud_score != null && inv.fraud_score > 30 && inv.invoice_number) {
        generatedInsights.push({
          id: `fraud-${inv.id}`,
          type: 'fraud',
          title: 'Fraud Risk Detected',
          message: `Invoice ${inv.invoice_number} has a fraud risk score of ${inv.fraud_score.toFixed(1)}%. Review recommended.`,
          action: {
            label: 'Investigate',
            link: `/invoices/${inv.id}`
          },
          severity: inv.fraud_score > 70 ? 'high' : inv.fraud_score > 50 ? 'medium' : 'low',
          timestamp: new Date(inv.created_at)
        });
      }
    });

    // 3.5. Validation Errors Alert (for invoices with validation issues)
    const recentValidationErrors = invoices.filter((inv) => {
      if (!inv.created_at) return false;
      const invDate = new Date(inv.created_at);
      return invDate >= last48Hours && inv.validation_errors && Array.isArray(inv.validation_errors) && inv.validation_errors.length > 0;
    });

    if (recentValidationErrors.length > 0) {
      const errorCount = recentValidationErrors.length;
      generatedInsights.push({
        id: 'validation-errors-recent',
        type: 'anomaly',
        title: 'Validation Issues',
        message: `${errorCount} invoice${errorCount > 1 ? 's have' : ' has'} validation error${errorCount > 1 ? 's' : ''} in the last 48 hours requiring attention.`,
        action: {
          label: 'Review Errors',
          link: '/invoices?status=validation_failed'
        },
        severity: errorCount >= 3 ? 'high' : 'medium',
        timestamp: new Date()
      });
    }

    // 4. Trend Insight: Processing volume comparison
    const recentInvoices = invoices.filter((inv) => {
      if (!inv.created_at) return false;
      const invDate = new Date(inv.created_at);
      return invDate >= last30Days;
    });

    const olderInvoices = invoices.filter((inv) => {
      if (!inv.created_at) return false;
      const invDate = new Date(inv.created_at);
      const olderStart = new Date(now.getTime() - 60 * 24 * 60 * 60 * 1000);
      const olderEnd = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000);
      return invDate >= olderStart && invDate < olderEnd;
    });

    // Trend Insight: Processing volume comparison
    if (recentInvoices.length > 0 && olderInvoices.length > 0) {
      const recentAvg = recentInvoices.length / 30;
      const olderAvg = olderInvoices.length / 30;
      const changePercent = ((recentAvg - olderAvg) / olderAvg) * 100;

      if (Math.abs(changePercent) >= 10) {
        generatedInsights.push({
          id: 'trend-volume',
          type: 'trend',
          title: 'Trend Insight',
          message: `Processing volume is ${changePercent > 0 ? '+' : ''}${changePercent.toFixed(0)}% ${changePercent > 0 ? 'higher' : 'lower'} than your monthly average.`,
          severity: Math.abs(changePercent) > 30 ? 'high' : Math.abs(changePercent) > 20 ? 'medium' : 'low',
          timestamp: new Date()
        });
      }
    } else if (recentInvoices.length > 0) {
      // Show trend insight even if we don't have older data for comparison
      const dailyAvg = recentInvoices.length / 30;
      if (dailyAvg > 0) {
        generatedInsights.push({
          id: 'trend-volume-recent',
          type: 'trend',
          title: 'Activity Insight',
          message: `Processing ${recentInvoices.length} invoice${recentInvoices.length > 1 ? 's' : ''} in the last 30 days (${dailyAvg.toFixed(1)} per day).`,
          severity: 'low',
          timestamp: new Date()
        });
      }
    }

    // Sort by severity and timestamp (most recent first)
    return generatedInsights.sort((a, b) => {
      const severityOrder = { high: 0, medium: 1, low: 2 };
      const severityDiff = severityOrder[a.severity] - severityOrder[b.severity];
      if (severityDiff !== 0) return severityDiff;
      return b.timestamp.getTime() - a.timestamp.getTime();
    }).slice(0, 5); // Limit to top 5 insights
  }, [invoices]);

  if (insights.length === 0) {
    return (
      <div className="ai-neural-feed" style={{
        background: 'rgba(255, 255, 255, 0.03)',
        border: '1px solid rgba(255, 255, 255, 0.1)',
        borderRadius: 'var(--pro-radius-lg)',
        padding: 'var(--pro-space-lg)',
        boxShadow: '0 8px 32px rgba(0, 0, 0, 0.4), 0 2px 8px rgba(0, 0, 0, 0.3)',
        backdropFilter: 'blur(10px)',
        WebkitBackdropFilter: 'blur(10px)'
      }}>
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--pro-space-sm)',
          marginBottom: 'var(--pro-space-md)',
          paddingBottom: 'var(--pro-space-md)',
          borderBottom: '1px solid rgba(255, 255, 255, 0.1)'
        }}>
          <FaBrain style={{ fontSize: '18px', color: 'var(--pro-accent-primary)' }} />
          <h3 style={{
            margin: 0,
            fontSize: 'var(--pro-text-base)',
            fontWeight: 600,
            color: 'var(--pro-text-primary)'
          }}>
            Feed
          </h3>
        </div>
        <div style={{
          padding: 'var(--pro-space-xl)',
          textAlign: 'center',
          color: 'var(--pro-text-tertiary)',
          fontSize: 'var(--pro-text-sm)'
        }}>
          <FaBrain style={{ fontSize: '32px', marginBottom: 'var(--pro-space-sm)', opacity: 0.5 }} />
          <div>All systems operational. No insights at this time.</div>
        </div>
      </div>
    );
  }

  return (
    <div className="ai-neural-feed" style={{
      background: 'rgba(255, 255, 255, 0.03)',
      border: '1px solid rgba(255, 255, 255, 0.1)',
      borderRadius: 'var(--pro-radius-lg)',
      padding: 'var(--pro-space-lg)',
      boxShadow: '0 8px 32px rgba(0, 0, 0, 0.4), 0 2px 8px rgba(0, 0, 0, 0.3)',
      backdropFilter: 'blur(10px)',
      WebkitBackdropFilter: 'blur(10px)',
      display: 'flex',
      flexDirection: 'column',
      gap: 'var(--pro-space-md)'
    }}>
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--pro-space-sm)',
        marginBottom: 'var(--pro-space-xs)',
        paddingBottom: 'var(--pro-space-md)',
        borderBottom: '1px solid rgba(255, 255, 255, 0.1)'
      }}>
        <FaBrain style={{ fontSize: '18px', color: 'var(--pro-accent-primary)' }} />
        <h3 style={{
          margin: 0,
          fontSize: 'var(--pro-text-base)',
          fontWeight: 600,
          color: 'var(--pro-text-primary)'
        }}>
          Feed
        </h3>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--pro-space-sm)' }}>
        {insights.map((insight) => {
          const getIcon = () => {
            switch (insight.type) {
              case 'anomaly':
                return <FaExclamationTriangle style={{ fontSize: '14px' }} />;
              case 'confidence':
                return <FaEye style={{ fontSize: '14px' }} />;
              case 'trend':
                return <FaChartLine style={{ fontSize: '14px' }} />;
              case 'fraud':
                return <FaExclamationTriangle style={{ fontSize: '14px' }} />;
              default:
                return <FaBrain style={{ fontSize: '14px' }} />;
            }
          };

          const getSeverityColor = () => {
            switch (insight.severity) {
              case 'high':
                return 'var(--pro-error)';
              case 'medium':
                return 'var(--pro-warning)';
              case 'low':
                return 'var(--pro-info)';
              default:
                return 'var(--pro-text-tertiary)';
            }
          };

          const getSeverityBg = () => {
            switch (insight.severity) {
              case 'high':
                return 'rgba(239, 68, 68, 0.15)';
              case 'medium':
                return 'rgba(245, 158, 11, 0.15)';
              case 'low':
                return 'rgba(59, 130, 246, 0.15)';
              default:
                return 'rgba(255, 255, 255, 0.05)';
            }
          };

          return (
            <div
              key={insight.id}
              className="insight-card"
              style={{
                background: 'rgba(255, 255, 255, 0.05)',
                border: `1px solid ${getSeverityColor()}40`,
                borderRadius: 'var(--pro-radius-md)',
                padding: 'var(--pro-space-md)',
                transition: 'all 0.2s ease',
                position: 'relative',
                overflow: 'hidden'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = 'rgba(255, 255, 255, 0.08)';
                e.currentTarget.style.transform = 'translateX(2px)';
                e.currentTarget.style.boxShadow = '0 4px 16px rgba(0, 0, 0, 0.3)';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = 'rgba(255, 255, 255, 0.05)';
                e.currentTarget.style.transform = 'translateX(0)';
                e.currentTarget.style.boxShadow = 'none';
              }}
            >
              {/* Severity indicator bar */}
              <div style={{
                position: 'absolute',
                left: 0,
                top: 0,
                bottom: 0,
                width: '3px',
                background: getSeverityColor(),
                borderRadius: 'var(--pro-radius-sm) 0 0 var(--pro-radius-sm)'
              }} />

              <div style={{ display: 'flex', alignItems: 'flex-start', gap: 'var(--pro-space-sm)', paddingLeft: 'var(--pro-space-sm)' }}>
                <div style={{
                  width: '32px',
                  height: '32px',
                  borderRadius: '50%',
                  background: getSeverityBg(),
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: getSeverityColor(),
                  flexShrink: 0
                }}>
                  {getIcon()}
                </div>

                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{
                    fontSize: 'var(--pro-text-xs)',
                    fontWeight: 600,
                    color: getSeverityColor(),
                    marginBottom: '4px',
                    textTransform: 'uppercase',
                    letterSpacing: '0.5px'
                  }}>
                    {insight.title}
                  </div>
                  <div style={{
                    fontSize: 'var(--pro-text-sm)',
                    color: 'var(--pro-text-primary)',
                    lineHeight: '1.5',
                    marginBottom: insight.action ? 'var(--pro-space-sm)' : 0
                  }}>
                    {insight.message}
                  </div>
                  {insight.action && (
                    <Link
                      to={insight.action.link}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '4px',
                        fontSize: 'var(--pro-text-xs)',
                        fontWeight: 600,
                        color: 'var(--pro-accent-primary)',
                        textDecoration: 'none',
                        marginTop: 'var(--pro-space-xs)',
                        transition: 'all 0.2s'
                      }}
                      onMouseEnter={(e) => {
                        e.currentTarget.style.color = 'var(--pro-accent-secondary)';
                        e.currentTarget.style.gap = '6px';
                      }}
                      onMouseLeave={(e) => {
                        e.currentTarget.style.color = 'var(--pro-accent-primary)';
                        e.currentTarget.style.gap = '4px';
                      }}
                    >
                      {insight.action.label}
                      <FaEye style={{ fontSize: '10px' }} />
                    </Link>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
