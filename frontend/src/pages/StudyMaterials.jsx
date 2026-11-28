import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Upload,
  FileText,
  Trash2,
  MessageSquare,
  HelpCircle,
  Eye,
  CheckCircle2,
  AlertCircle,
  Clock,
  Layers,
  Sparkles,
  BookOpen
} from 'lucide-react';
import { documentsApi } from '../api/client';

const SUBJECTS = ['Mathematics', 'Science', 'English', 'Social Science', 'Physics', 'Chemistry', 'Biology', 'Accountancy', 'Business Studies', 'Economics', 'History', 'Geography', 'Political Science', 'Computer Science', 'Informatics Practices'];
const CLASSES = ['Class 6', 'Class 7', 'Class 8', 'Class 9', 'Class 10', 'Class 11', 'Class 12'];

export default function StudyMaterials({ studentInfo }) {
  const navigate = useNavigate();
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);

  // Upload state
  const [file, setFile] = useState(null);
  const [subject, setSubject] = useState(studentInfo?.favorite_subject || 'Science');
  const [classGrade, setClassGrade] = useState(studentInfo?.target_class || 'Class 10');
  const [educationLevel, setEducationLevel] = useState('School');
  const [branch, setBranch] = useState(studentInfo?.branch || 'General');
  const [semester, setSemester] = useState(studentInfo?.semester || '');
  const [university, setUniversity] = useState(studentInfo?.university || '');
  const [scheme, setScheme] = useState(studentInfo?.scheme || '');
  const [academicYear, setAcademicYear] = useState(studentInfo?.academic_year || '');
  const [documentType, setDocumentType] = useState('Notes');
  const [moduleName, setModuleName] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadMessage, setUploadMessage] = useState(null);
  const [previewDoc, setPreviewDoc] = useState(null);

  useEffect(() => {
    fetchDocuments();
  }, []);

  useEffect(() => {
    setEducationLevel(studentInfo?.education_level || 'School');
    setUniversity(studentInfo?.university || '');
    setScheme(studentInfo?.scheme || '');
    setBranch(studentInfo?.branch || 'General');
    setAcademicYear(studentInfo?.academic_year || '');
    setSemester(studentInfo?.semester || '');
    setClassGrade(studentInfo?.target_class || 'Class 10');
    setSubject(studentInfo?.favorite_subject || '');
  }, [studentInfo]);

  const fetchDocuments = async () => {
    try {
      const res = await documentsApi.list();
      setDocuments(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      const selected = e.target.files[0];
      if (!selected.name.toLowerCase().endsWith('.pdf')) {
        alert('Please select a valid PDF file.');
        return;
      }
      setFile(selected);
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;

    setUploading(true);
    setUploadMessage(null);

    const formData = new FormData();
    formData.append('file', file);
    formData.append('subject', subject);
    formData.append('class_grade', educationLevel === 'Engineering' ? academicYear : classGrade);
    formData.append('education_level', educationLevel);
    formData.append('university', university);
    formData.append('scheme', scheme);
    formData.append('branch', educationLevel === 'Engineering' ? branch : 'General');
    formData.append('academic_year', educationLevel === 'Engineering' ? academicYear : '');
    formData.append('semester', educationLevel === 'Engineering' ? semester : '');
    formData.append('document_type', documentType);
    formData.append('module', moduleName);

    try {
      const res = await documentsApi.upload(formData);
      setUploadMessage({ type: 'success', text: res.data.message });
      setFile(null);
      fetchDocuments();
    } catch (err) {
      const msg = err.response?.data?.detail || 'Failed to upload and process PDF.';
      setUploadMessage({ type: 'error', text: msg });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (docId, filename) => {
    if (!window.confirm(`Are you sure you want to delete "${filename}"?`)) return;
    try {
      await documentsApi.delete(docId);
      setDocuments(documents.filter((d) => d.id !== docId));
    } catch (err) {
      console.error(err);
      alert('Failed to delete document.');
    }
  };

  const handlePreview = async (docId) => {
    try {
      const res = await documentsApi.get(docId);
      setPreviewDoc(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  const formatFileSize = (bytes) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Page Header */}
      <div>
        <h2 className="text-xl font-bold text-slate-900 tracking-tight">
          My Study Materials & Textbooks
        </h2>
        <p className="text-xs text-slate-500 mt-1">
          Upload PDF textbooks, chapter notes, or syllabus guides. ExamMate AI indexes them into ChromaDB for instant semantic search and grounded answers.
        </p>
      </div>

      {/* Upload Box */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6">
        <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2 mb-4">
          <Upload className="w-4 h-4 text-brand-600" />
          Upload New PDF Material
        </h3>

        <form onSubmit={handleUpload} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">{educationLevel === 'Engineering' ? 'VTU Subject (exact syllabus name)' : 'NCERT Subject'}</label>
              {educationLevel === 'Engineering' ? (
                <input required value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Enter exact subject name from official VTU syllabus" className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs" />
              ) : (
                <select value={subject} onChange={(e) => setSubject(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700">
                  {SUBJECTS.map((value) => <option key={value}>{value}</option>)}
                </select>
              )}
            </div>
            {educationLevel === 'School' ? <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1.5">NCERT Class</label>
              <select value={classGrade} onChange={(e) => setClassGrade(e.target.value)} className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs font-medium text-slate-700">
                {CLASSES.map((value) => <option key={value}>{value}</option>)}
              </select>
            </div> : <div className="p-3 bg-indigo-50 border border-indigo-100 rounded-xl text-xs text-indigo-900">
              <strong>VTU scope:</strong> {scheme || 'Scheme not set'} · {branch} · {academicYear || 'Year not set'} · Semester {semester || 'not set'}
            </div>}
          </div>

          {educationLevel === 'Engineering' && (
            <p className="text-[11px] text-slate-500">Subjects are entered from your verified VTU syllabus; ExamMate does not bundle or guess scheme-specific courses or codes.</p>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select value={documentType} onChange={(e) => setDocumentType(e.target.value)} className="bg-slate-50 border rounded-xl px-3 py-2 text-xs">{['Notes','Textbook','Question Paper','Laboratory Manual','Syllabus'].map((value) => <option key={value}>{value}</option>)}</select>
            <input value={moduleName} onChange={(e) => setModuleName(e.target.value)} className="bg-slate-50 border rounded-xl px-3 py-2 text-xs" placeholder="Module / Chapter" />
          </div>

          {/* Drag & Drop Area */}
          <div className="relative border-2 border-dashed border-slate-300 hover:border-brand-500 rounded-2xl p-6 text-center transition-colors bg-slate-50/50">
            <input
              type="file"
              accept=".pdf"
              onChange={handleFileChange}
              className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
            />
            <div className="flex flex-col items-center justify-center space-y-2">
              <div className="w-12 h-12 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center">
                <FileText className="w-6 h-6" />
              </div>
              <div className="text-xs">
                {file ? (
                  <p className="font-bold text-slate-800">
                    Selected: <span className="text-brand-600">{file.name}</span> ({formatFileSize(file.size)})
                  </p>
                ) : (
                  <>
                    <span className="font-semibold text-brand-600">Click to upload</span> or drag and drop your PDF here
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      Max file size: 30MB • Standard textbooks and revision guides supported
                    </p>
                  </>
                )}
              </div>
            </div>
          </div>

          {uploadMessage && (
            <div
              className={`p-3 rounded-xl text-xs flex items-center gap-2 ${
                uploadMessage.type === 'success'
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : 'bg-rose-50 text-rose-800 border border-rose-200'
              }`}
            >
              {uploadMessage.type === 'success' ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              ) : (
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
              )}
              <span>{uploadMessage.text}</span>
            </div>
          )}

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!file || uploading}
              className="px-5 py-2.5 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-40 disabled:cursor-not-allowed text-white font-semibold text-xs shadow-xs transition-colors flex items-center gap-2"
            >
              {uploading ? (
                <>
                  <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Extracting Text & Generating Embeddings...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4" />
                  Upload & Index Material
                </>
              )}
            </button>
          </div>
        </form>
      </div>

      {/* Uploaded Documents List */}
      <div className="bg-white rounded-2xl border border-slate-200/80 shadow-xs p-6">
        <h3 className="text-sm font-bold text-slate-900 flex items-center justify-between mb-4">
          <span className="flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-brand-600" />
            Uploaded Study Materials ({documents.length})
          </span>
        </h3>

        {loading ? (
          <div className="py-12 text-center text-slate-400 text-xs">
            Loading materials...
          </div>
        ) : documents.length === 0 ? (
          <div className="py-12 text-center text-slate-400">
            <FileText className="w-10 h-10 mx-auto text-slate-300 mb-2" />
            <p className="text-xs font-semibold text-slate-600">No study materials uploaded yet</p>
            <p className="text-[11px] text-slate-400 mt-1">
              Upload your textbook chapters or lecture notes above to start grounded AI learning.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {documents.map((doc) => (
              <div
                key={doc.id}
                className="p-4 rounded-xl border border-slate-200/80 hover:border-brand-300 hover:shadow-sm transition-all bg-white flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="w-8 h-8 rounded-lg bg-brand-50 text-brand-600 flex items-center justify-center shrink-0">
                      <FileText className="w-4 h-4" />
                    </div>
                    <span className="px-2 py-0.5 rounded-full bg-slate-100 text-[10px] font-semibold text-slate-600">
                      {doc.subject}
                    </span>
                  </div>

                  <h4 className="font-bold text-xs text-slate-900 mt-3 truncate" title={doc.filename}>
                    {doc.filename}
                  </h4>

                  <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11px] text-slate-500 bg-slate-50 p-2 rounded-lg">
                    <div>
                      <span className="text-slate-400 block text-[10px]">Pages</span>
                      <strong className="text-slate-800">{doc.page_count}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Knowledge Chunks</span>
                      <strong className="text-slate-800">{doc.chunk_count}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Size</span>
                      <strong className="text-slate-800">{formatFileSize(doc.file_size)}</strong>
                    </div>
                    <div>
                      <span className="text-slate-400 block text-[10px]">Class</span>
                      <strong className="text-slate-800">{doc.class_grade}</strong>
                    </div>
                  </div>
                </div>

                {/* Actions */}
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => navigate(`/chat?doc=${doc.id}`)}
                      className="p-1.5 rounded-lg text-brand-600 hover:bg-brand-50 transition-colors"
                      title="Ask questions grounded in this PDF"
                    >
                      <MessageSquare className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => navigate(`/quiz-generator?doc=${doc.id}`)}
                      className="p-1.5 rounded-lg text-purpleBrand-600 hover:bg-purple-50 transition-colors"
                      title="Generate quiz from this PDF"
                    >
                      <HelpCircle className="w-4 h-4" />
                    </button>
                    <button
                      onClick={() => handlePreview(doc.id)}
                      className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 transition-colors"
                      title="Preview extracted chunks & pages"
                    >
                      <Eye className="w-4 h-4" />
                    </button>
                  </div>
                  <button
                    onClick={() => handleDelete(doc.id, doc.filename)}
                    className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-50 transition-colors"
                    title="Delete document"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Preview Chunks Modal */}
      {previewDoc && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[80vh] flex flex-col p-6 shadow-2xl border border-slate-200">
            <div className="flex items-center justify-between pb-3 border-b border-slate-100">
              <div className="flex items-center gap-2">
                <FileText className="w-5 h-5 text-brand-600" />
                <h3 className="font-bold text-sm text-slate-900 truncate max-w-md">
                  Extracted Chunks: {previewDoc.filename}
                </h3>
              </div>
              <button
                onClick={() => setPreviewDoc(null)}
                className="text-slate-400 hover:text-slate-600 font-bold"
              >
                ✕
              </button>
            </div>

            <div className="flex-1 overflow-y-auto py-4 space-y-3">
              {previewDoc.chunks_preview?.map((chunk) => (
                <div
                  key={chunk.id}
                  className="p-3 rounded-xl bg-slate-50 border border-slate-200/80 text-xs text-slate-800"
                >
                  <div className="flex items-center justify-between text-[10px] font-semibold text-slate-400 mb-1">
                    <span>Chunk #{chunk.chunk_index + 1}</span>
                    <span className="bg-white px-2 py-0.5 rounded border border-slate-200 text-brand-700">
                      Page {chunk.page_number}
                    </span>
                  </div>
                  <p className="leading-relaxed whitespace-pre-wrap">{chunk.content}</p>
                </div>
              ))}
            </div>

            <div className="pt-3 border-t border-slate-100 flex justify-end">
              <button
                onClick={() => setPreviewDoc(null)}
                className="px-4 py-2 rounded-xl bg-brand-600 text-white font-semibold text-xs hover:bg-brand-700"
              >
                Close Preview
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
