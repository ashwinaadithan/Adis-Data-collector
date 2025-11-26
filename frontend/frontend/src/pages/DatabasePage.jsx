import React, { useState, useEffect, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '../components/ui/table';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../components/ui/dialog';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../components/ui/select';
import { Eye, Trash2, Search, Download, Database, Filter, ChevronLeft, ChevronRight, MoreHorizontal, CheckSquare, Square, ArrowUp, ArrowUpDown, ArrowDown, X } from 'lucide-react';
import { collectionAPI } from '../lib/api';
import { toast } from 'sonner';
import { formatDate } from '../lib/utils';

export const DatabasePage = () => {
  const [records, setRecords] = useState([]);
  const [isLoading, setIsLoading] = useState(false);
  const [selectedRecord, setSelectedRecord] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [selectedIds, setSelectedIds] = useState(new Set());
  const [sortField, setSortField] = useState(null);
  const [sortDirection, setSortDirection] = useState('asc');
  const [showScrollTop, setShowScrollTop] = useState(false);
  const tableScrollRef = useRef(null);
  const limit = 20;

  useEffect(() => {
    fetchRecords();
  }, [page, categoryFilter]);

  useEffect(() => {
    const scrollContainer = tableScrollRef.current;
    if (!scrollContainer) return;

    const handleScroll = () => {
      setShowScrollTop(scrollContainer.scrollTop > 300);
    };

    scrollContainer.addEventListener('scroll', handleScroll);
    return () => scrollContainer.removeEventListener('scroll', handleScroll);
  }, []);

  const fetchRecords = async (searchTerm = searchQuery) => {
    setIsLoading(true);
    try {
      const params = {
        page,
        limit,
        category: categoryFilter !== 'all' ? categoryFilter : undefined,
        search: searchTerm && searchTerm.trim() ? searchTerm : undefined,
      };
      const data = await collectionAPI.browseDatabase(params);
      setRecords(data.records || []);
      setTotalPages(Math.ceil((data.total || 0) / limit));
      setSelectedIds(new Set()); // Clear selection on refresh
    } catch (error) {
      toast.error('Failed to fetch records: ' + error.message);
    } finally {
      setIsLoading(false);
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Are you sure you want to delete this record?')) return;
    try {
      await collectionAPI.deleteRecord(id);
      toast.success('Record deleted successfully');
      fetchRecords();
    } catch (error) {
      toast.error('Failed to delete record: ' + error.message);
    }
  };

  const handleBulkDelete = async () => {
    if (!window.confirm(`Delete ${selectedIds.size} records?`)) return;
    try {
      await Promise.all(Array.from(selectedIds).map(id => collectionAPI.deleteRecord(id)));
      toast.success(`${selectedIds.size} records deleted`);
      fetchRecords();
    } catch (error) {
      toast.error('Failed to delete some records');
    }
  };

  const handleExport = (format) => {
    const dataToExport = records.filter(r => selectedIds.size === 0 || selectedIds.has(r.id));
    const content = format === 'json'
      ? JSON.stringify(dataToExport, null, 2)
      : dataToExport.map(r => Object.values(r).join(',')).join('\n');

    const blob = new Blob([content], { type: format === 'json' ? 'application/json' : 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `export_${new Date().toISOString()}.${format}`;
    a.click();
  };

  const toggleSelection = (id) => {
    const newSelected = new Set(selectedIds);
    if (newSelected.has(id)) newSelected.delete(id);
    else newSelected.add(id);
    setSelectedIds(newSelected);
  };

  const toggleAll = () => {
    if (selectedIds.size === records.length) setSelectedIds(new Set());
    else setSelectedIds(new Set(records.map(r => r.id)));
  };

  const handleSearch = () => {
    setPage(1);
    fetchRecords(searchQuery);
  };

  const handleSort = (field) => {
    if (sortField === field) {
      setSortDirection(prev => prev === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortDirection('asc');
    }
  };

  const scrollToTop = () => {
    tableScrollRef.current?.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const getSortedRecords = () => {
    if (!sortField) return records;

    return [...records].sort((a, b) => {
      let aVal = a[sortField];
      let bVal = b[sortField];

      if (typeof aVal === 'string') aVal = aVal.toLowerCase();
      if (typeof bVal === 'string') bVal = bVal.toLowerCase();

      if (sortDirection === 'asc') {
        return aVal > bVal ? 1 : -1;
      } else {
        return aVal < bVal ? 1 : -1;
      }
    });
  };

  const SortIcon = ({ field }) => {
    if (sortField !== field) return <ArrowUpDown className="w-3 h-3 text-muted-foreground/40" />;
    return sortDirection === 'asc'
      ? <ArrowUp className="w-3 h-3 text-primary" />
      : <ArrowDown className="w-3 h-3 text-primary" />;
  };

  const getConfidenceColor = (confidence) => {
    const value = confidence * 100;
    if (value >= 70) return 'from-green-500/80 to-green-600/80';
    if (value >= 40) return 'from-yellow-500/80 to-orange-500/80';
    return 'from-red-500/80 to-red-600/80';
  };

  const sortedRecords = getSortedRecords();

  return (
    <div className="h-full flex flex-col space-y-4 md:space-y-6 pb-4">
      {/* Header and Filters */}
      <div className="glass-panel rounded-xl p-4 md:p-6 sticky top-0 z-30 backdrop-blur-xl">
        <div className="flex flex-col md:flex-row gap-4 items-center justify-between">
          <div className="flex items-center gap-3 w-full md:w-auto">
            <h2 className="text-lg md:text-xl font-semibold flex items-center gap-2">
              <Database className="w-5 h-5 md:w-6 md:h-6 text-primary" />
              Database
            </h2>
            {selectedIds.size > 0 && (
              <motion.div
                initial={{ opacity: 0, x: -20 }}
                animate={{ opacity: 1, x: 0 }}
                className="flex items-center gap-2 ml-2 md:ml-4"
              >
                <span className="text-xs md:text-sm text-muted-foreground">{selectedIds.size} selected</span>
                <button
                  onClick={handleBulkDelete}
                  className="text-xs bg-destructive/10 text-destructive px-2 md:px-3 py-1 rounded-md hover:bg-destructive/20 transition-colors"
                >
                  Delete
                </button>
              </motion.div>
            )}
          </div>

          <div className="flex flex-col md:flex-row gap-3 w-full md:w-auto">
            <div className="relative group flex-1 md:w-64">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <input
                placeholder="Search records..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                className="w-full bg-background border border-input rounded-md py-2 pl-9 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-ring transition-all"
              />
              {searchQuery && (
                <button
                  onClick={() => {
                    setSearchQuery('');
                    fetchRecords('');
                  }}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 hover:bg-secondary rounded-full transition-colors"
                >
                  <X className="w-3 h-3" />
                </button>
              )}
            </div>

            <div className="flex gap-2">
              <Select value={categoryFilter} onValueChange={setCategoryFilter}>
                <SelectTrigger className="w-[140px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Categories</SelectItem>
                  <SelectItem value="products">Products</SelectItem>
                  <SelectItem value="movies">Movies</SelectItem>
                  <SelectItem value="books">Books</SelectItem>
                </SelectContent>
              </Select>

              <div className="flex rounded-md border border-input bg-background overflow-hidden">
                <button
                  onClick={() => handleExport('csv')}
                  className="px-3 py-2 hover:bg-secondary border-r border-input transition-colors"
                  title="Export CSV"
                >
                  <span className="text-xs font-medium">CSV</span>
                </button>
                <button
                  onClick={() => handleExport('json')}
                  className="px-3 py-2 hover:bg-secondary transition-colors"
                  title="Export JSON"
                >
                  <span className="text-xs font-medium">JSON</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Records List Container */}
      <div className="glass-panel rounded-xl overflow-hidden flex-1 flex flex-col relative min-h-[500px] md:min-h-0">
        {isLoading && (
          <div className="absolute inset-0 bg-background/50 backdrop-blur-sm z-20 flex items-center justify-center">
            <div className="flex flex-col items-center gap-3">
              <div className="w-10 h-10 border-3 border-primary border-t-transparent rounded-full animate-spin" />
              <span className="text-sm text-muted-foreground">Loading...</span>
            </div>
          </div>
        )}

        {/* Scrollable Content Area */}
        <div
          ref={tableScrollRef}
          className="flex-1 overflow-auto database-scroll"
          style={{ maxHeight: 'calc(100vh - 280px)' }}
        >
          {records.length === 0 && !isLoading ? (
            <div className="flex flex-col items-center justify-center h-full min-h-[400px] text-center p-8">
              <motion.div
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                className="flex flex-col items-center gap-4"
              >
                <div className="relative">
                  <Database className="w-16 h-16 md:w-20 md:h-20 text-muted-foreground/20" />
                  <div className="absolute -bottom-1 -right-1 w-6 h-6 bg-secondary rounded-full flex items-center justify-center">
                    <Search className="w-3 h-3 text-muted-foreground" />
                  </div>
                </div>
                <div>
                  <p className="text-base md:text-lg font-medium text-muted-foreground mb-1">No records found</p>
                  <p className="text-sm text-muted-foreground/60">Try adjusting your search or filters</p>
                </div>
                {(searchQuery || categoryFilter !== 'all') && (
                  <button
                    onClick={() => {
                      setSearchQuery('');
                      setCategoryFilter('all');
                      setPage(1);
                      fetchRecords('');
                    }}
                    className="mt-2 px-4 py-2 bg-primary/10 hover:bg-primary/20 text-primary rounded-md text-sm font-medium transition-colors"
                  >
                    Clear Filters
                  </button>
                )}
              </motion.div>
            </div>
          ) : (
            <>
              {/* Desktop Table View */}
              <div className="hidden md:block">
                <Table>
                  <TableHeader className="sticky top-0 bg-background/95 backdrop-blur-sm z-10">
                    <TableRow className="hover:bg-transparent border-b">
                      <TableHead className="w-[50px]">
                        <button onClick={toggleAll} className="p-1 hover:bg-secondary rounded transition-colors">
                          {selectedIds.size === records.length && records.length > 0 ?
                            <CheckSquare className="w-4 h-4 text-primary" /> :
                            <Square className="w-4 h-4 text-muted-foreground" />
                          }
                        </button>
                      </TableHead>
                      <TableHead>
                        <button
                          onClick={() => handleSort('name')}
                          className="flex items-center gap-2 hover:text-foreground transition-colors group"
                        >
                          Name
                          <SortIcon field="name" />
                        </button>
                      </TableHead>
                      <TableHead>
                        <button
                          onClick={() => handleSort('category')}
                          className="flex items-center gap-2 hover:text-foreground transition-colors group"
                        >
                          Category
                          <SortIcon field="category" />
                        </button>
                      </TableHead>
                      <TableHead>
                        <button
                          onClick={() => handleSort('confidence')}
                          className="flex items-center gap-2 hover:text-foreground transition-colors group"
                        >
                          Confidence
                          <SortIcon field="confidence" />
                        </button>
                      </TableHead>
                      <TableHead>Source</TableHead>
                      <TableHead className="text-right">Actions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    <AnimatePresence mode="popLayout">
                      {sortedRecords.map((record, index) => (
                        <motion.tr
                          key={record.id}
                          initial={{ opacity: 0, y: 20 }}
                          animate={{ opacity: 1, y: 0 }}
                          exit={{ opacity: 0, x: -100 }}
                          transition={{ delay: index * 0.02 }}
                          className="group border-b border-border/50 hover:bg-secondary/30 transition-colors"
                        >
                          <TableCell>
                            <button
                              onClick={() => toggleSelection(record.id)}
                              className="p-1 hover:bg-secondary rounded transition-colors"
                            >
                              {selectedIds.has(record.id) ?
                                <CheckSquare className="w-4 h-4 text-primary" /> :
                                <Square className="w-4 h-4 text-muted-foreground" />
                              }
                            </button>
                          </TableCell>
                          <TableCell className="font-medium">{record.name || 'N/A'}</TableCell>
                          <TableCell>
                            <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-secondary/80 text-secondary-foreground border border-border/50">
                              {record.category}
                            </span>
                          </TableCell>
                          <TableCell>
                            <div className="flex items-center gap-2">
                              <div className="h-2 w-20 bg-secondary/50 rounded-full overflow-hidden">
                                <motion.div
                                  initial={{ width: 0 }}
                                  animate={{ width: `${(record.confidence || 0) * 100}%` }}
                                  className={`h-full bg-gradient-to-r ${getConfidenceColor(record.confidence || 0)}`}
                                />
                              </div>
                              <span className="text-xs font-medium text-muted-foreground min-w-[3ch]">
                                {Math.round((record.confidence || 0) * 100)}%
                              </span>
                            </div>
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground max-w-[200px] truncate">
                            {record.source_url || 'N/A'}
                          </TableCell>
                          <TableCell className="text-right">
                            <div className="flex justify-end gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                              <button
                                onClick={() => setSelectedRecord(record)}
                                className="p-2 hover:bg-secondary rounded-md transition-colors"
                                title="View Details"
                              >
                                <Eye className="w-4 h-4" />
                              </button>
                              <button
                                onClick={() => handleDelete(record.id)}
                                className="p-2 hover:bg-destructive/10 text-destructive rounded-md transition-colors"
                                title="Delete"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </div>
                          </TableCell>
                        </motion.tr>
                      ))}
                    </AnimatePresence>
                  </TableBody>
                </Table>
              </div>

              {/* Mobile Card View */}
              <div className="md:hidden space-y-3 p-4">
                <AnimatePresence mode="popLayout">
                  {sortedRecords.map((record, index) => (
                    <motion.div
                      key={record.id}
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      exit={{ opacity: 0, x: -100 }}
                      transition={{ delay: index * 0.02 }}
                      className={`p-4 rounded-lg border transition-all ${selectedIds.has(record.id)
                          ? 'border-primary bg-primary/5 shadow-md shadow-primary/10'
                          : 'border-border bg-card hover:border-border/80'
                        }`}
                    >
                      <div className="flex justify-between items-start mb-3">
                        <div className="flex items-start gap-3 flex-1 min-w-0">
                          <button
                            onClick={() => toggleSelection(record.id)}
                            className="mt-1 p-1 hover:bg-secondary rounded transition-colors flex-shrink-0"
                          >
                            {selectedIds.has(record.id) ?
                              <CheckSquare className="w-5 h-5 text-primary" /> :
                              <Square className="w-5 h-5 text-muted-foreground" />
                            }
                          </button>
                          <div className="flex-1 min-w-0">
                            <h3 className="font-medium text-base truncate">{record.name || 'N/A'}</h3>
                            <span className="text-xs text-muted-foreground">{formatDate(record.created_at)}</span>
                          </div>
                        </div>
                        <div className="flex gap-1 ml-2">
                          <button
                            onClick={() => setSelectedRecord(record)}
                            className="p-2 hover:bg-secondary rounded-full transition-colors"
                          >
                            <Eye className="w-4 h-4" />
                          </button>
                          <button
                            onClick={() => handleDelete(record.id)}
                            className="p-2 hover:bg-destructive/10 text-destructive rounded-full transition-colors"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                      <div className="pl-9 space-y-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-secondary/80 text-secondary-foreground border border-border/50">
                            {record.category}
                          </span>
                          <div className="flex items-center gap-2 flex-1 min-w-[120px]">
                            <div className="h-1.5 flex-1 bg-secondary/50 rounded-full overflow-hidden">
                              <div
                                className={`h-full bg-gradient-to-r ${getConfidenceColor(record.confidence || 0)}`}
                                style={{ width: `${(record.confidence || 0) * 100}%` }}
                              />
                            </div>
                            <span className="text-xs font-medium text-muted-foreground">
                              {Math.round((record.confidence || 0) * 100)}%
                            </span>
                          </div>
                        </div>
                        <p className="text-xs text-muted-foreground truncate">{record.source_url || 'N/A'}</p>
                      </div>
                    </motion.div>
                  ))}
                </AnimatePresence>
              </div>
            </>
          )}
        </div>

        {/* Pagination - Sticky Bottom */}
        {totalPages > 1 && (
          <div className="p-3 md:p-4 border-t border-border flex justify-center gap-3 md:gap-4 bg-background/95 backdrop-blur-sm sticky bottom-0">
            <button
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={page === 1}
              className="p-2 rounded-md border border-input hover:bg-secondary disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <div className="flex items-center px-3 md:px-4 text-sm font-medium">
              Page <span className="mx-1.5 text-primary">{page}</span> of {totalPages}
            </div>
            <button
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              disabled={page === totalPages}
              className="p-2 rounded-md border border-input hover:bg-secondary disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}

        {/* Scroll to Top Button */}
        <AnimatePresence>
          {showScrollTop && (
            <motion.button
              initial={{ opacity: 0, scale: 0.8 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.8 }}
              onClick={scrollToTop}
              className="fixed bottom-24 right-6 md:bottom-8 md:right-8 p-3 bg-primary text-primary-foreground rounded-full shadow-lg hover:shadow-xl transition-all z-30 hover:scale-110"
              title="Scroll to top"
            >
              <ArrowUp className="w-5 h-5" />
            </motion.button>
          )}
        </AnimatePresence>
      </div>

      {/* Record Detail Dialog */}
      <Dialog open={!!selectedRecord} onOpenChange={() => setSelectedRecord(null)}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Record Details</DialogTitle>
          </DialogHeader>
          {selectedRecord && (
            <div className="space-y-6">
              <div>
                <Label>Name</Label>
                <p className="text-lg font-medium mt-1">{selectedRecord.name}</p>
              </div>
              <div>
                <Label>Description</Label>
                <p className="text-sm mt-1 text-muted-foreground leading-relaxed">
                  {selectedRecord.description || 'N/A'}
                </p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div>
                  <Label>Category</Label>
                  <div className="mt-1">
                    <span className="px-2.5 py-1 rounded-full text-xs font-medium bg-secondary/80 text-secondary-foreground border border-border/50">
                      {selectedRecord.category}
                    </span>
                  </div>
                </div>
                <div>
                  <Label>Confidence</Label>
                  <div className="flex items-center gap-2 mt-2">
                    <div className="h-2 flex-1 bg-secondary/50 rounded-full overflow-hidden">
                      <div
                        className={`h-full bg-gradient-to-r ${getConfidenceColor(selectedRecord.confidence || 0)}`}
                        style={{ width: `${(selectedRecord.confidence || 0) * 100}%` }}
                      />
                    </div>
                    <span className="text-sm font-medium">
                      {Math.round((selectedRecord.confidence || 0) * 100)}%
                    </span>
                  </div>
                </div>
              </div>
              <div>
                <Label>Source URL</Label>
                <a
                  href={selectedRecord.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sm mt-1 text-primary hover:underline break-all block"
                >
                  {selectedRecord.source_url}
                </a>
              </div>
              <div>
                <Label>Raw Data</Label>
                <pre className="text-xs bg-secondary/30 p-4 rounded-lg mt-2 overflow-x-auto font-mono border border-border/50">
                  {JSON.stringify(selectedRecord, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
};

const Label = ({ children }) => (
  <label className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{children}</label>
);

export default DatabasePage;